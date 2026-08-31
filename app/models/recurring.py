"""
Récurrences : salaires, loyers, abonnements, prélèvements, virements permanents.

--------------------------------------------------------------------------------
POURQUOI CE MODULE EXISTE MAINTENANT
--------------------------------------------------------------------------------
Le moteur de génération viendra plus tard, mais la STRUCTURE doit exister dès
maintenant : `Transaction.recurring_rule_id` est une clé étrangère, et l'ajouter
après coup imposerait une migration sur une table déjà volumineuse, alors qu'elle
est gratuite tant que la table est vide.

--------------------------------------------------------------------------------
POURQUOI UN GABARIT DE JAMBES ET NON UN MONTANT
--------------------------------------------------------------------------------
Une récurrence doit pouvoir générer n'importe quelle transaction, y compris celles
que le modèle en partie double rend possibles :

    un virement permanent vers un livret       deux jambes de comptes
    une échéance de prêt                       capital + intérêts + assurance
    un abonnement ventilé en deux postes       deux jambes de catégories

Un simple couple (montant, catégorie) ne couvrirait que le cas le plus pauvre —
la dépense mono-catégorie — et il faudrait tout reprendre au premier virement
permanent. `RecurringPostingTemplate` reproduit donc la structure de `Posting`,
sans les dates.

--------------------------------------------------------------------------------
LES PIÈGES DE CALENDRIER SONT DANS LE MODÈLE, PAS DANS LE CODE
--------------------------------------------------------------------------------
    le 31 dans un mois de 30 jours   `day_of_month = 31` + ramené au dernier jour
    un prélèvement un dimanche       `business_day_adjustment` : la banque le
                                     passe le jour ouvré suivant, et la date
                                     réelle décide du mois budgétaire
    un loyer révisé annuellement     `indexation_index` + `indexation_month` :
                                     un loyer indexé sur l'IRL change de montant
                                     tous les ans, une projection à montant
                                     constant est fausse dès la deuxième année
    une facture d'électricité        `amount_kind = ESTIMATED` : le montant varie,
                                     la projection doit l'afficher comme estimé
                                     et non comme un engagement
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


class Frequency(str, enum.Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"  # toutes les deux semaines : paie hebdomadaire anglo-saxonne
    MONTHLY = "monthly"
    BIMONTHLY = "bimonthly"  # tous les deux mois (certaines factures d'énergie)
    QUARTERLY = "quarterly"
    SEMI_ANNUAL = "semi_annual"
    ANNUAL = "annual"


class BusinessDayAdjustment(str, enum.Enum):
    """
    Que faire quand l'échéance tombe un week-end ou un jour férié. Détermine à
    quel MOIS budgétaire l'opération est rattachée — un prélèvement du 31 mai
    reporté au 2 juin change le résultat du mois de mai.
    """

    NONE = "none"  # date théorique conservée
    FOLLOWING = "following"  # jour ouvré suivant : usage bancaire le plus courant
    PRECEDING = "preceding"  # jour ouvré précédent
    MODIFIED_FOLLOWING = "modified_following"  # suivant, sauf si l'on change de mois — alors précédent


class AmountKind(str, enum.Enum):
    FIXED = "fixed"  # montant contractuel : loyer, abonnement
    ESTIMATED = "estimated"  # montant variable estimé : énergie, téléphone hors forfait
    INDEXED = "indexed"  # révisé selon un indice (IRL pour un loyer, inflation)


class RecurringRule(Base, PublicIdMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "recurring_rules"
    __table_args__ = (
        CheckConstraint("interval_count > 0", name="ck_recurring_interval_positive"),
        CheckConstraint(
            "day_of_month IS NULL OR (day_of_month BETWEEN 1 AND 31)",
            name="ck_recurring_day_of_month_range",
        ),
        CheckConstraint("weekday IS NULL OR (weekday BETWEEN 1 AND 7)", name="ck_recurring_weekday_range"),
        CheckConstraint(
            "month_of_year IS NULL OR (month_of_year BETWEEN 1 AND 12)",
            name="ck_recurring_month_range",
        ),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_recurring_end_after_start"),
        # Une fin par date OU par nombre d'occurrences, jamais les deux : deux
        # bornes concurrentes rendraient indéterminée la dernière échéance.
        CheckConstraint(
            "NOT (end_date IS NOT NULL AND occurrence_count IS NOT NULL)",
            name="ck_recurring_single_end_condition",
        ),
        # Une récurrence hebdomadaire a besoin d'un jour de semaine, une mensuelle
        # d'un jour de mois. Sans cette contrainte, une règle incomplète produit
        # zéro occurrence en silence — panne invisible.
        CheckConstraint(
            "(frequency IN ('weekly', 'biweekly') AND weekday IS NOT NULL) "
            "OR (frequency IN ('monthly', 'bimonthly', 'quarterly', 'semi_annual', 'annual') "
            "AND day_of_month IS NOT NULL) "
            "OR (frequency = 'daily')",
            name="ck_recurring_anchor_matches_frequency",
        ),
        CheckConstraint(
            "(amount_kind = 'indexed' AND indexation_index IS NOT NULL) OR (amount_kind <> 'indexed')",
            name="ck_recurring_indexed_requires_index",
        ),
        Index(
            "ix_recurring_rules_next_occurrence",
            "next_occurrence_on",
            postgresql_where=text("is_active AND deleted_at IS NULL"),
        ),
        Index("ix_recurring_rules_owner", "owner_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    # RESTRICT : la suppression d'un utilisateur passe par l'anonymisation. Une
    # récurrence sur un compte joint doit survivre au départ de son créateur,
    # sinon le co-titulaire perd la projection de ses charges communes.
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)

    label: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)

    frequency: Mapped[Frequency] = mapped_column(sql_enum(Frequency, "recurring_frequency"), nullable=False)
    # Multiplicateur de la fréquence : (MONTHLY, 3) équivaut à un trimestre, ce
    # qui évite de multiplier les membres d'enum pour chaque combinaison.
    interval_count: Mapped[int] = mapped_column(Integer, server_default="1", nullable=False)

    day_of_month: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 31 admis, ramené au dernier jour
    weekday: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1 = lundi ... 7 = dimanche (ISO 8601)
    month_of_year: Mapped[int | None] = mapped_column(Integer, nullable=True)  # ancre d'une règle annuelle

    business_day_adjustment: Mapped[BusinessDayAdjustment] = mapped_column(
        sql_enum(BusinessDayAdjustment, "business_day_adjustment"),
        server_default=BusinessDayAdjustment.FOLLOWING.value,
        nullable=False,
    )

    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    occurrence_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    amount_kind: Mapped[AmountKind] = mapped_column(
        sql_enum(AmountKind, "recurring_amount_kind"), server_default=AmountKind.FIXED.value, nullable=False
    )
    # Indice de révision (IRL, ICC, CPI...) et mois de révision. Chaîne libre,
    # pour la même raison que `Account.product_code` : les indices diffèrent par
    # pays et par type de contrat.
    indexation_index: Mapped[str | None] = mapped_column(String(40), nullable=True)
    indexation_month: Mapped[int | None] = mapped_column(Integer, nullable=True)
    indexation_last_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)

    # Métadonnées reportées sur les transactions générées.
    kind: Mapped[str] = mapped_column(String(40), nullable=False)  # valeur de TransactionKind
    payment_method: Mapped[str | None] = mapped_column(String(40), nullable=True)  # valeur de PaymentMethod
    merchant_id: Mapped[int | None] = mapped_column(
        ForeignKey("merchants.id", ondelete="SET NULL"), nullable=True
    )
    card_id: Mapped[int | None] = mapped_column(
        ForeignKey("payment_cards.id", ondelete="SET NULL"), nullable=True
    )

    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    # Génération automatique ou simple proposition. Une régularisation d'énergie
    # ne doit pas s'inscrire d'office au relevé : elle doit être confirmée.
    auto_generate: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    # Combien de jours à l'avance les occurrences sont créées en `SCHEDULED`,
    # pour alimenter la projection de trésorerie.
    generate_days_ahead: Mapped[int] = mapped_column(Integer, server_default="60", nullable=False)

    # Curseur de génération. Dénormalisé mais DATÉ, donc conforme à la doctrine
    # du module `account.py` : ces deux champs disent exactement où en est le
    # moteur, et une valeur périmée est visible plutôt que fausse.
    last_generated_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_occurrence_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    owner: Mapped["User"] = relationship(back_populates="recurring_rules")
    posting_templates: Mapped[list["RecurringPostingTemplate"]] = relationship(
        back_populates="rule", cascade="all, delete-orphan"
    )
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="recurring_rule")


class RecurringPostingTemplate(Base):
    """
    Gabarit d'une jambe. Même structure que `Posting`, sans les dates : ce qui
    permet à une récurrence de générer un virement, une échéance ventilée ou une
    dépense simple avec le même mécanisme.

    L'invariant de somme nulle ne s'applique PAS ici : un gabarit de dépense
    variable peut ne définir qu'une seule jambe (la catégorie), la jambe de compte
    étant complétée au montant constaté à la génération. Le contrôle a lieu sur la
    transaction produite, où il a un sens.
    """

    __tablename__ = "recurring_posting_templates"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(account_id, category_id) = 1",
            name="ck_recurring_template_exactly_one_target",
        ),
        # Pas de contrainte `amount <> 0` : un gabarit à montant variable porte
        # légitimement 0, complété à la génération.
        Index("ix_recurring_templates_rule", "rule_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[int] = mapped_column(
        ForeignKey("recurring_rules.id", ondelete="CASCADE"), nullable=False
    )

    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), nullable=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True
    )

    # Signé, même convention que `Posting.amount` : débit positif, crédit négatif.
    amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    # Répartition en pourcentage plutôt qu'en montant fixe : permet de ventiler
    # une facture variable (« 70 % chauffage, 30 % eau chaude ») dont le total
    # n'est connu qu'à la réception.
    share_of_total: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)

    memo: Mapped[str | None] = mapped_column(String(255), nullable=True)

    rule: Mapped["RecurringRule"] = relationship(back_populates="posting_templates")
