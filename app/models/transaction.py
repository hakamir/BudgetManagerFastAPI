"""
Transactions et écritures : le « flux ».

================================================================================
POURQUOI LA PARTIE DOUBLE
================================================================================
L'ancien modèle imposait `amount > 0` et déduisait le sens du montant du type de
la catégorie. Toute opération était donc soit une DÉPENSE, soit un REVENU. Or une
grande partie des mouvements d'un particulier n'est ni l'un ni l'autre :

    Courant -> Livret A (500 €)      deux écritures non liées : une « dépense »
                                     de 500 et un « revenu » de 500, soit
                                     +500 € de revenus et +500 € de dépenses
                                     entièrement fictifs
    Échéance de prêt (900 €)         une « dépense » de 900, alors que 850 sont
                                     du capital — un transfert de patrimoine, pas
                                     une charge
    Retrait au distributeur (100 €)  une « dépense », puis les achats en espèces
                                     recomptent les mêmes 100 €
    Versement sur PEA                l'épargne apparaît comme de la consommation
    Arbitrage d'assurance-vie        inexprimable

Toutes les statistiques de dépenses et de revenus étaient donc structurellement
fausses dès que l'utilisateur avait plus d'un compte — c'est-à-dire toujours.

Le modèle retenu sépare l'ÉVÉNEMENT de ses JAMBES :

    Transaction   l'événement économique : un libellé, des dates, un statut, un
                  commerçant. Ne porte aucun montant.
    Posting       une jambe : un montant signé qui vise un compte, une catégorie
                  ou une position. Une transaction en a au moins deux.

--------------------------------------------------------------------------------
CONVENTION DE SIGNE : DÉBIT POSITIF
--------------------------------------------------------------------------------
`Posting.amount` est positif au débit, négatif au crédit, et la somme des jambes
d'une transaction vaut TOUJOURS zéro. Cette convention n'est pas arbitraire :
elle fait coïncider l'intuition de l'utilisateur et la rigueur comptable.

    Sur un compte d'ACTIF (courant, livret)   + = entrée, - = sortie
                                              exactement ce que l'utilisateur lit
                                              sur son relevé
    Sur un compte de PASSIF (prêt, carte      + = la dette diminue
    de crédit)                                le solde reste négatif : on doit
    Sur une catégorie de DÉPENSE              + = une charge est constatée
                                              les dépenses s'additionnent en
                                              positif dans les statistiques
    Sur une catégorie de REVENU               - = un revenu est constaté
                                              la couche de présentation inverse
                                              le signe d'après CategoryGroup.type

Exemples complets — la somme est nulle dans tous les cas :

    Courses de 50 € payées par carte
        compte courant                 -50
        catégorie « alimentation »      +50

    Ticket de 105 € ventilé (le SPLIT devient gratuit)
        compte courant                -105
        catégorie « courses »           +60
        catégorie « entretien »         +30
        catégorie « alcool »            +15

    Virement de 500 € du courant vers le Livret A (aucune dépense, aucun revenu)
        compte courant                -500
        compte Livret A               +500

    Échéance de prêt de 900 € = 850 capital + 40 intérêts + 10 assurance
        compte courant                -900
        compte de prêt                +850   la dette diminue
        catégorie « intérêts »          +40   seule charge réelle
        catégorie « assurance »         +10

    Salaire de 2 000 €
        compte courant               +2000
        catégorie « salaire »        -2000

L'invariant `SUM(amount) = 0` est vérifié en base par un trigger à contrainte
différée (voir migrations/sql/invariants.sql) : il ne peut pas être contourné par
un import bâclé ou un bug de service.

--------------------------------------------------------------------------------
CE QUE CETTE STRUCTURE DÉBLOQUE, EN PLUS DES VIREMENTS
--------------------------------------------------------------------------------
  - la ventilation multi-catégories (aucun modèle supplémentaire nécessaire) ;
  - le remboursement partiel imputé sur la bonne catégorie de dépense, au lieu
    d'être maquillé en revenu — le budget « courses » reste juste ;
  - l'échéance de prêt correctement séparée en capital / intérêts / assurance ;
  - les opérations de bourse, via `Posting.holding_id` ;
  - le multi-devises, chaque jambe portant son montant d'origine et son taux.

================================================================================
TROIS DATES ET UN STATUT
================================================================================
Toutes les banques du monde manipulent trois dates et un état. Le modèle
précédent en avait une et aucun.

    operation_date  quand l'opération a eu lieu (achat, ordre donné)
    booked_on       quand elle apparaît au relevé — c'est la date qui rattache
                    l'opération à un mois budgétaire
    value_date      date de valeur : celle sur laquelle courent les intérêts.
                    Sans elle, le calcul d'intérêts d'un livret est faux.
    settlement_date pour une carte à débit différé : quand le prélèvement groupé
                    touche réellement le compte

`status` distingue le prévisionnel du réalisé (indispensable à l'échéancier), et
permet d'annuler sans supprimer — une autorisation carte qui expire, un
prélèvement rejeté.

C'est la combinaison statut + `settlement_date` qui permet d'afficher à la fois
le SOLDE COMPTABLE et le SOLDE DISPONIBLE. Sans elle, un utilisateur en débit
différé — pratique très répandue en France — voit un solde faux toute l'année.

================================================================================
CE QUI A DISPARU ET POURQUOI
================================================================================
`owner_id` sur la transaction a été retiré. L'habilitation se lit sur
`AccountHolder` : c'est le compte qui détermine qui peut voir et saisir. Un
`owner_id` sur la transaction créait une seconde notion de propriété qui divergeait
de la première — sur un compte joint, une transaction pouvait appartenir à
quelqu'un qui n'était plus titulaire. Ne subsiste que `created_by_id`, purement
informatif : qui a saisi.
"""

from __future__ import annotations

import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import PublicIdMixin, SoftDeleteMixin, TimestampMixin
from app.models.types import Money, Rate, sql_enum


class TransactionKind(str, enum.Enum):
    """
    Intention de l'opération. N'est PAS la source de vérité du sens des
    montants — celle-ci est dans les `Posting`. Sert au filtrage, à l'affichage
    et à l'exclusion des mouvements neutres des statistiques de dépenses.

    Le cas critique : `TRANSFER` doit être exclu des agrégats « dépenses » et
    « revenus », faute de quoi le double comptage dénoncé en tête de module
    revient par la porte de la présentation.
    """

    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"  # entre deux comptes de l'utilisateur : ni dépense ni revenu
    REFUND = "refund"  # remboursement imputé sur la catégorie de dépense d'origine
    CHARGEBACK = "chargeback"  # opération contestée et recréditée
    FEE = "fee"  # frais bancaires, commission d'intervention, cotisation carte
    INTEREST = "interest"  # intérêts créditeurs ou débiteurs
    TAX = "tax"  # prélèvements sociaux, impôt
    LOAN_DISBURSEMENT = "loan_disbursement"  # déblocage des fonds d'un prêt
    LOAN_PAYMENT = "loan_payment"  # échéance : capital + intérêts + assurance
    EARLY_REPAYMENT = "early_repayment"  # remboursement anticipé
    TRADE = "trade"  # achat, vente, arbitrage de titres
    DISTRIBUTION = "distribution"  # dividende, coupon, revenu de SCPI
    OPENING_BALANCE = "opening_balance"  # solde initial : une écriture comme une autre
    ADJUSTMENT = "adjustment"  # régularisation après rapprochement
    OTHER = "other"


class TransactionStatus(str, enum.Enum):
    SCHEDULED = "scheduled"  # prévisionnel : généré par une récurrence ou un échéancier
    PENDING = "pending"  # autorisée mais pas encore débitée (carte différée, chèque en cours)
    BOOKED = "booked"  # comptabilisée par la banque
    RECONCILED = "reconciled"  # confirmée conforme au relevé : la période est verrouillée
    CANCELLED = "cancelled"  # annulée (autorisation expirée) : conservée, exclue des soldes
    REJECTED = "rejected"  # rejetée (prélèvement refusé, provision insuffisante)
    DISPUTED = "disputed"  # contestée auprès de la banque, sort en attente


class PaymentMethod(str, enum.Enum):
    CARD = "card"
    CONTACTLESS = "contactless"
    WITHDRAWAL = "withdrawal"  # retrait au distributeur
    DIRECT_DEBIT = "direct_debit"  # prélèvement SEPA
    TRANSFER = "transfer"  # virement
    INSTANT_TRANSFER = "instant_transfer"  # virement instantané
    STANDING_ORDER = "standing_order"  # virement permanent
    CHECK = "check"  # chèque : d'où l'utilité de la date de valeur
    CASH = "cash"
    WALLET = "wallet"  # paiement mobile, monnaie électronique
    INTERNAL = "internal"  # écriture interne à l'établissement (capitalisation d'intérêts)
    OTHER = "other"


class Transaction(Base, PublicIdMixin, TimestampMixin, SoftDeleteMixin):
    """
    L'événement. Ne porte AUCUN montant : ils sont tous sur les `Posting`.

    `gross_amount` est la seule exception, et c'est une projection contrainte par
    la base et non une saisie : elle vaut la somme des jambes au débit, maintenue
    par le même trigger que l'invariant de partie double. Elle existe pour qu'une
    liste de transactions (« Carrefour — 105,00 € ») s'affiche sans agréger les
    postings à chaque ligne. Conformément à la doctrine du module `account.py`,
    elle est admise parce qu'elle est vérifiée par la base, pas parce qu'on
    espère que le service la tienne à jour.
    """

    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("gross_amount >= 0", name="ck_transaction_gross_non_negative"),
        CheckConstraint("length(currency) = 3", name="ck_transaction_currency_iso4217"),
        CheckConstraint("booked_on >= operation_date", name="ck_transaction_booked_after_operation"),
        CheckConstraint(
            "settlement_date IS NULL OR settlement_date >= operation_date",
            name="ck_transaction_settlement_after_operation",
        ),
        # Idempotence d'import. Sans cette garantie, chaque réimport d'un même
        # relevé duplique tout l'historique — et le jour où un agrégateur DSP2
        # sera branché, il rejouera fatalement des opérations déjà reçues.
        UniqueConstraint("external_source", "external_id", name="uq_transaction_external_ref"),
        # La requête dominante d'un gestionnaire multi-comptes est « les
        # opérations de ce mois, les plus récentes d'abord ». Indexée depuis les
        # postings via `ix_postings_account_transaction` ; ici, l'index sert le
        # filtrage par date et par statut sur l'ensemble du périmètre visible.
        Index(
            "ix_transactions_booked_on",
            "booked_on",
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index("ix_transactions_status_booked", "status", "booked_on"),
        Index("ix_transactions_merchant", "merchant_id"),
        Index("ix_transactions_card_booked", "card_id", "booked_on"),
        Index("ix_transactions_recurring_rule", "recurring_rule_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    # Qui a SAISI l'opération — jamais qui la « possède ». L'habilitation se lit
    # sur `AccountHolder` (cf. en-tête). SET NULL : l'anonymisation d'un
    # utilisateur ne doit pas emporter les opérations d'un compte joint.
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    kind: Mapped[TransactionKind] = mapped_column(sql_enum(TransactionKind, "transaction_kind"), nullable=False)
    status: Mapped[TransactionStatus] = mapped_column(
        sql_enum(TransactionStatus, "transaction_status"),
        server_default=TransactionStatus.BOOKED.value,
        nullable=False,
    )

    label: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    merchant_id: Mapped[int | None] = mapped_column(
        ForeignKey("merchants.id", ondelete="SET NULL"), nullable=True
    )
    payment_method: Mapped[PaymentMethod | None] = mapped_column(
        sql_enum(PaymentMethod, "payment_method"), nullable=True
    )

    # Carte utilisée. Indispensable au calcul de consommation des plafonds : sans
    # ce lien, un `CardLimit` stocké serait inexploitable.
    card_id: Mapped[int | None] = mapped_column(
        ForeignKey("payment_cards.id", ondelete="SET NULL"), nullable=True
    )

    # --- Les trois dates, plus le règlement (cf. en-tête) --------------------
    operation_date: Mapped[date] = mapped_column(Date, nullable=False)
    booked_on: Mapped[date] = mapped_column(Date, nullable=False)
    value_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    settlement_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Des dates civiles et non des horodatages : avec un `DateTime` en fuseau, une
    # opération passée juste après minuit peut se lire comme appartenant au mois
    # précédent et faire dériver tout un budget mensuel.

    # --- Projection contrainte par la base (cf. docstring) ------------------
    gross_amount: Mapped[Decimal] = mapped_column(Money, server_default="0", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    # --- Origine ------------------------------------------------------------
    external_source: Mapped[str | None] = mapped_column(String(40), nullable=True)  # "csv_ca", "powens"...
    external_id: Mapped[str | None] = mapped_column(String(120), nullable=True)

    recurring_rule_id: Mapped[int | None] = mapped_column(
        ForeignKey("recurring_rules.id", ondelete="SET NULL"), nullable=True
    )

    # Contre-passation : une opération erronée déjà rapprochée ne se corrige pas,
    # elle s'annule par une écriture inverse qui pointe vers elle. Conserve la
    # trace de l'erreur au lieu de la faire disparaître.
    reverses_transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )

    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    created_by: Mapped["User | None"] = relationship(back_populates="created_transactions")
    merchant: Mapped["Merchant | None"] = relationship(back_populates="transactions")
    card: Mapped["PaymentCard | None"] = relationship(back_populates="transactions")
    postings: Mapped[list["Posting"]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )
    tags: Mapped[list["Tag"]] = relationship(secondary="transaction_tags", back_populates="transactions")
    attachments: Mapped[list["Attachment"]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan"
    )
    trades: Mapped[list["Trade"]] = relationship(back_populates="transaction")
    distributions: Mapped[list["Distribution"]] = relationship(back_populates="transaction")
    loan_schedule_entries: Mapped[list["LoanScheduleEntry"]] = relationship(back_populates="transaction")
    recurring_rule: Mapped["RecurringRule | None"] = relationship(back_populates="transactions")


class Posting(Base):
    """
    Une jambe d'écriture. Vise EXACTEMENT une cible parmi trois :

        account_id   un compte réel : l'argent bouge
        category_id  une catégorie : une charge ou un produit est constaté
        holding_id   une position de titres : de la valeur entre ou sort du
                     portefeuille

    Trois cibles et non deux : sans `holding_id`, l'invariant « somme des jambes
    = 0 » serait faux sur toute opération de bourse et il faudrait le désactiver,
    donc le perdre partout. Cf. l'exemple détaillé dans `investment.py`.

    Signe : positif au débit, négatif au crédit. Cf. le tableau en tête de module.
    """

    __tablename__ = "postings"
    __table_args__ = (
        # Le cœur du modèle : une cible et une seule. `num_nonnulls` est une
        # fonction PostgreSQL native, évaluée à l'insertion — pas de trigger
        # nécessaire pour cette partie.
        CheckConstraint(
            "num_nonnulls(account_id, category_id, holding_id) = 1",
            name="ck_posting_exactly_one_target",
        ),
        # Un montant nul ne représente rien et fausserait les comptages
        # d'écritures. Une opération sans effet doit être annulée, pas mise à zéro.
        CheckConstraint("amount <> 0", name="ck_posting_amount_not_zero"),
        CheckConstraint("length(currency) = 3", name="ck_posting_currency_iso4217"),
        # Cohérence multi-devises : les trois champs vont ensemble ou aucun. Un
        # montant d'origine sans taux rend la conversion invérifiable ; un taux
        # sans montant d'origine ne sert à rien.
        CheckConstraint(
            "num_nonnulls(original_amount, original_currency, exchange_rate) IN (0, 3)",
            name="ck_posting_fx_fields_all_or_none",
        ),
        CheckConstraint(
            "exchange_rate IS NULL OR exchange_rate > 0", name="ck_posting_exchange_rate_positive"
        ),
        # « Les opérations de ce compte, les plus récentes d'abord » est la requête
        # dominante d'un gestionnaire multi-comptes — elle passe désormais par les
        # postings, d'où cet index et non plus un index sur un `owner_id`.
        Index("ix_postings_account_transaction", "account_id", "transaction_id"),
        Index("ix_postings_category", "category_id"),
        Index("ix_postings_holding", "holding_id"),
        Index("ix_postings_transaction", "transaction_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False
    )

    # RESTRICT sur les trois cibles : supprimer un compte, une catégorie ou une
    # position qui porte des écritures romprait l'équilibre des transactions
    # concernées. La suppression passe par l'archivage (`is_active`, `closed_on`).
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True
    )
    holding_id: Mapped[int | None] = mapped_column(
        ForeignKey("holdings.id", ondelete="RESTRICT"), nullable=True
    )

    # Montant signé dans la devise de la cible. Débit positif, crédit négatif.
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    # --- Multi-devises ------------------------------------------------------
    # Ce que l'utilisateur a réellement payé, avant conversion : 100.0000 USD.
    # `amount` porte la contre-valeur dans la devise du compte, telle que la
    # banque l'a débitée. `exchange_rate` est donc le taux EFFECTIVEMENT
    # appliqué — celui du relevé, commission incluse si elle y est fondue — et
    # non un taux de référence. Le taux de marché vit dans `fx.ExchangeRate` et
    # sert à valoriser, jamais à recalculer une opération passée.
    original_amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    original_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    exchange_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)

    # Attribution d'une jambe à une personne sur un compte partagé : « ces 60 €
    # de courses sont à ma charge, ces 45 € à la sienne ». Répond au besoin de
    # partage des dépenses sans dupliquer la transaction.
    attributed_to_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    memo: Mapped[str | None] = mapped_column(String(255), nullable=True)

    transaction: Mapped["Transaction"] = relationship(back_populates="postings")
    account: Mapped["Account | None"] = relationship(back_populates="postings")
    category: Mapped["Category | None"] = relationship(back_populates="postings")
    holding: Mapped["Holding | None"] = relationship(back_populates="postings")
    attributed_to: Mapped["User | None"] = relationship(back_populates="attributed_postings")


class Tag(Base, PublicIdMixin, TimestampMixin):
    """
    Étiquette libre, axe TRANSVERSE aux catégories.

    Une transaction n'a qu'une catégorie par jambe, ce qui interdit de regrouper
    « Vacances Italie 2026 » : ce projet réunit de l'essence, des restaurants et
    un hôtel, chacun devant rester dans sa propre catégorie pour que les
    statistiques par poste demeurent justes. Un tag est le seul moyen d'avoir les
    deux lectures simultanément.
    """

    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("owner_id", "name", name="uq_tag_owner_name"),
        Index("ix_tags_owner", "owner_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)

    name: Mapped[str] = mapped_column(String(60), nullable=False)
    color: Mapped[str | None] = mapped_column(String(9), nullable=True)  # #RRGGBB ou #RRGGBBAA

    # Un tag peut délimiter un projet daté (un voyage, des travaux) : les bornes
    # permettent de proposer le tag automatiquement sur la période et de clore le
    # projet sans le supprimer.
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    owner: Mapped["User"] = relationship(back_populates="tags")
    transactions: Mapped[list["Transaction"]] = relationship(
        secondary="transaction_tags", back_populates="tags"
    )


class TransactionTag(Base):
    """Table d'association. Déclarée explicitement plutôt qu'en `Table()` nue pour
    porter la clé primaire composite et rester lisible dans les migrations."""

    __tablename__ = "transaction_tags"

    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)


class Attachment(Base, PublicIdMixin):
    """
    Justificatif rattaché à une opération : ticket, facture, contrat.

    Le fichier n'est pas en base — seule sa CLÉ de stockage l'est. Stocker des
    binaires dans PostgreSQL alourdit les sauvegardes et la réplication sans
    bénéfice.
    """

    __tablename__ = "attachments"
    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="ck_attachment_size_positive"),
        Index("ix_attachments_transaction", "transaction_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False
    )

    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False, unique=True)

    uploaded_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Un justificatif peut valoir preuve pour une garantie ou une déclaration
    # fiscale : le marquer évite qu'une purge automatique l'emporte.
    is_permanent: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    transaction: Mapped["Transaction"] = relationship(back_populates="attachments")
