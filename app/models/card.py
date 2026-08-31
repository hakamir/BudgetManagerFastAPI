"""
Cartes de paiement.

--------------------------------------------------------------------------------
POURQUOI UNE CARTE N'EST PAS UN COMPTE
--------------------------------------------------------------------------------
L'ancien `AccountType.CREDIT_CARD` fusionnait deux objets qui ne coïncident
qu'aux États-Unis :

  France / Europe continentale
    La carte est un MOYEN DE PAIEMENT rattaché à un compte courant. Elle n'a pas
    de solde propre. Ce qui la caractérise : des PLAFONDS, et un mode de débit
    immédiat ou différé.

  États-Unis / Royaume-Uni
    La *credit card* est un vrai compte de crédit renouvelable : solde propre,
    `credit_limit`, cycle de relevé, APR, paiement minimum.

Modéliser la carte séparément permet aux deux réalités de coexister sans enum
national ni branche conditionnelle : c'est `debit_mode` qui pilote le
comportement, et `PaymentCard.account_id` désigne dans les deux cas « le compte
sur lequel la carte opère » — un compte courant (ASSET) en France, un compte de
crédit (LIABILITY) aux États-Unis.

    debit_mode = IMMEDIATE  -> account = compte courant, débit à l'opération
    debit_mode = DEFERRED   -> account = compte courant, postings en PENDING
                               jusqu'à `settlement_day` (cf. Transaction.status
                               et settlement_date : c'est ce qui permet
                               d'afficher solde comptable ET solde disponible,
                               impossible autrement)
    debit_mode = CREDIT     -> account = compte LIABILITY, remboursement = un
                               virement compte courant -> compte carte
    debit_mode = PREPAID    -> account = compte WALLET rechargeable

--------------------------------------------------------------------------------
LES PLAFONDS SONT GLISSANTS, PAS CALENDAIRES
--------------------------------------------------------------------------------
Point décisif et propre à la pratique française : « 1 500 € sur 30 jours
glissants », « 500 € de retrait sur 7 jours glissants ». Une colonne
`monthly_limit` serait fausse — le 1er du mois ne remet pas le compteur à zéro.
D'où `LimitWindow.ROLLING_DAYS` + `window_days`, à côté de `CALENDAR_MONTH` qui
couvre les banques (et pays) fonctionnant par cycle de relevé.

Il en faut aussi PLUSIEURS par carte, avec des fenêtres différentes : paiement,
retrait tous distributeurs, retrait dans le réseau de sa banque, sans contact.
D'où une table dédiée et non des colonnes.
"""

from __future__ import annotations

import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import PublicIdMixin, SoftDeleteMixin, TimestampMixin
from app.models.types import Money, Rate, sql_enum


class CardNetwork(str, enum.Enum):
    CB = "cb"  # Cartes Bancaires (réseau domestique français, souvent co-badgé)
    VISA = "visa"
    MASTERCARD = "mastercard"
    AMEX = "amex"
    UNIONPAY = "unionpay"
    MAESTRO = "maestro"
    PRIVATE = "private"  # carte privative d'enseigne (carte de magasin)
    OTHER = "other"


class DebitMode(str, enum.Enum):
    """Pilote tout le comportement de la carte. Cf. en-tête du module."""

    IMMEDIATE = "immediate"  # débit immédiat
    DEFERRED = "deferred"  # débit différé : achats groupés, prélevés le jour J
    CREDIT = "credit"  # crédit renouvelable (modèle anglo-saxon)
    PREPAID = "prepaid"  # carte prépayée / rechargeable
    WITHDRAWAL_ONLY = "withdrawal_only"  # carte de retrait seule


class CardStatus(str, enum.Enum):
    ACTIVE = "active"
    BLOCKED = "blocked"  # opposition temporaire (mise en pause par l'utilisateur)
    LOST_OR_STOLEN = "lost_or_stolen"  # opposition définitive
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class LimitKind(str, enum.Enum):
    """
    Nature du plafond. Les banques françaises en distinguent couramment quatre à
    six, avec des montants et des fenêtres différents : un seul champ « plafond »
    ne permettrait pas de répondre à « combien puis-je encore retirer ? ».
    """

    PAYMENT = "payment"  # plafond de paiement
    WITHDRAWAL = "withdrawal"  # plafond de retrait, tous distributeurs
    WITHDRAWAL_OWN_NETWORK = "withdrawal_own_network"  # retrait dans le réseau de sa banque (souvent plus élevé)
    WITHDRAWAL_ABROAD = "withdrawal_abroad"  # retrait hors zone euro
    CONTACTLESS = "contactless"  # sans contact : par opération et en cumul
    ONLINE = "online"  # paiement à distance
    CREDIT_LIMIT = "credit_limit"  # encours autorisé d'une carte de crédit (modèle anglo-saxon)


class LimitWindow(str, enum.Enum):
    PER_TRANSACTION = "per_transaction"  # par opération unitaire
    ROLLING_DAYS = "rolling_days"  # N jours glissants — le cas français (7 ou 30)
    CALENDAR_WEEK = "calendar_week"
    CALENDAR_MONTH = "calendar_month"  # mois civil
    STATEMENT_CYCLE = "statement_cycle"  # cycle de relevé (cartes de crédit anglo-saxonnes)
    TOTAL_OUTSTANDING = "total_outstanding"  # encours total à un instant donné, sans fenêtre


class PaymentCard(Base, PublicIdMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "payment_cards"
    __table_args__ = (
        # Le jour de prélèvement n'a de sens qu'en débit différé, et il doit être
        # un jour de mois valide. 31 est accepté : le service le ramène au dernier
        # jour des mois plus courts (cf. RecurringRule.business_day_adjustment,
        # même problème, même traitement).
        CheckConstraint(
            "settlement_day IS NULL OR (settlement_day BETWEEN 1 AND 31)",
            name="ck_card_settlement_day_range",
        ),
        CheckConstraint(
            "(debit_mode = 'deferred' AND settlement_day IS NOT NULL) OR (debit_mode <> 'deferred')",
            name="ck_card_deferred_requires_settlement_day",
        ),
        CheckConstraint("last4 IS NULL OR last4 ~ '^[0-9]{4}$'", name="ck_card_last4_digits"),
        CheckConstraint(
            "fx_fee_rate IS NULL OR (fx_fee_rate >= 0 AND fx_fee_rate < 1)",
            name="ck_card_fx_fee_rate_range",
        ),
        Index("ix_payment_cards_account", "account_id"),
        Index(
            "ix_payment_cards_holder",
            "holder_id",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    # Le compte sur lequel la carte opère. Compte courant en France, compte
    # LIABILITY pour une carte de crédit anglo-saxonne, WALLET pour une prépayée.
    # RESTRICT : perdre les cartes en supprimant un compte ferait disparaître le
    # rattachement des transactions déjà saisies.
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False)

    label: Mapped[str] = mapped_column(String(120), nullable=False)  # « Visa Premier — Rodolphe »
    network: Mapped[CardNetwork] = mapped_column(sql_enum(CardNetwork, "card_network"), nullable=False)
    debit_mode: Mapped[DebitMode] = mapped_column(sql_enum(DebitMode, "card_debit_mode"), nullable=False)
    status: Mapped[CardStatus] = mapped_column(
        sql_enum(CardStatus, "card_status"), server_default=CardStatus.ACTIVE.value, nullable=False
    )

    # Jamais le numéro complet : hors périmètre PCI-DSS, un PAN stocké est une
    # responsabilité qu'une application de budget n'a aucune raison d'assumer.
    # Les quatre derniers chiffres suffisent à identifier la carte sur un relevé.
    last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    expires_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Porteur de la carte. Distinct des titulaires du compte : sur un compte
    # joint, chaque co-titulaire a sa propre carte avec ses propres plafonds, et
    # une carte peut être remise à un mandataire (`HolderRole.AUTHORIZED`).
    # Sans ce champ, impossible de répondre à « qui a dépensé quoi » sur un
    # compte partagé.
    holder_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    # Jour de prélèvement du différé (ex : 30). Promu depuis `Account.attributes`
    # parce qu'il est lu par la projection de trésorerie.
    settlement_day: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # --- Frais de change ----------------------------------------------------
    # Commission prélevée sur un paiement en devise, typiquement un pourcentage
    # plus parfois un forfait. Ces valeurs servent à PROJETER un coût (« ce
    # voyage te coûtera environ X en frais »), jamais à recalculer une opération
    # passée : pour le passé, ce sont les montants réellement constatés qui font
    # foi (cf. Posting.original_amount et le module fx.py).
    fx_fee_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)  # 0.029500 = 2,95 %
    fx_fee_fixed: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    withdrawal_fee_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    withdrawal_fee_fixed: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    annual_fee: Mapped[Decimal | None] = mapped_column(Money, nullable=True)  # cotisation annuelle

    contactless_enabled: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)
    abroad_enabled: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)
    online_enabled: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    account: Mapped["Account"] = relationship(back_populates="cards")
    holder: Mapped["User | None"] = relationship(back_populates="cards")
    limits: Mapped[list["CardLimit"]] = relationship(
        back_populates="card", order_by="CardLimit.valid_from", cascade="all, delete-orphan"
    )
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="card")


class CardLimit(Base, TimestampMixin):
    """
    Plafond d'une carte, historisé.

    Historisé et non écrasé pour une raison concrète : le relèvement temporaire de
    plafond avant un achat important est une opération d'agence banale. Écraser la
    valeur ferait apparaître un dépassement là où il n'y en avait pas, dès qu'on
    recalcule une période passée.

    La consommation d'un plafond se calcule en agrégeant les `Posting` liés à des
    `Transaction` portant `card_id` sur la fenêtre voulue — d'où l'existence de
    `Transaction.card_id` : sans ce lien, un plafond stocké serait inexploitable.
    """

    __tablename__ = "card_limits"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_card_limit_amount_positive"),
        CheckConstraint("valid_to IS NULL OR valid_to > valid_from", name="ck_card_limit_period_valid"),
        # `window_days` n'existe que pour une fenêtre glissante, et il est
        # obligatoire dans ce cas : une fenêtre ROLLING_DAYS sans durée serait
        # incalculable, et une durée sur une fenêtre calendaire serait ignorée
        # silencieusement.
        CheckConstraint(
            "(window_type = 'rolling_days' AND window_days IS NOT NULL AND window_days > 0) "
            "OR (window_type <> 'rolling_days' AND window_days IS NULL)",
            name="ck_card_limit_window_days_matches_window",
        ),
        # Un seul plafond en vigueur par (carte, nature, fenêtre). Deux plafonds
        # de paiement actifs simultanément rendraient indéterminé celui qui
        # s'applique.
        Index(
            "uq_card_limits_current",
            "card_id",
            "kind",
            "window_type",
            unique=True,
            postgresql_where=text("valid_to IS NULL"),
        ),
        Index("ix_card_limits_card_period", "card_id", "valid_from"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    card_id: Mapped[int] = mapped_column(ForeignKey("payment_cards.id", ondelete="CASCADE"), nullable=False)

    kind: Mapped[LimitKind] = mapped_column(sql_enum(LimitKind, "card_limit_kind"), nullable=False)

    # Nommé `window_type` et non `window` : WINDOW est un mot réservé SQL.
    # SQLAlchemy cite l'identifiant dans la définition de colonne, mais pas dans
    # le texte brut d'une CheckConstraint — la migration échouerait avec une
    # erreur de syntaxe difficile à rattacher à sa cause.
    window_type: Mapped[LimitWindow] = mapped_column(
        sql_enum(LimitWindow, "card_limit_window"), nullable=False
    )

    # Nombre de jours de la fenêtre glissante : 7 ou 30 dans l'immense majorité
    # des cas français.
    window_days: Mapped[int | None] = mapped_column(Integer, nullable=True)

    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    # Un plafond relevé temporairement ne doit pas servir de base aux
    # projections : il redescendra.
    is_temporary: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)  # NULL = en vigueur

    card: Mapped["PaymentCard"] = relationship(back_populates="limits")
