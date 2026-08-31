"""
Intérêts : conventions de calcul, historique des taux, régime fiscal.

--------------------------------------------------------------------------------
POURQUOI LE TAUX NE SUFFIT PAS
--------------------------------------------------------------------------------
Connaître « 1,70 % » ne permet pas de calculer les intérêts d'un livret français.
La convention de calcul change le résultat, et l'utilisateur le verra
immédiatement en comparant à son relevé :

  RÈGLE DES QUINZAINES (livrets réglementés français)
    Un versement ne porte intérêt qu'à compter de la quinzaine SUIVANTE — les
    quinzaines commençant le 1er et le 16 de chaque mois. Un retrait fait perdre
    les intérêts de la quinzaine en cours. Un calcul journalier naïf donne donc
    un montant systématiquement différent de celui de la banque.

  CAPITALISATION
    Les livrets capitalisent au 31 décembre : les intérêts de l'année s'ajoutent
    au capital et produisent eux-mêmes des intérêts l'année suivante. Sans date
    de capitalisation, toute projection pluriannuelle est fausse.

  BASE DE COMPTAGE
    ACT/365, ACT/360, 30/360 : conventions distinctes, écarts de plusieurs euros
    sur un prêt. Un prêt immobilier français s'amortit usuellement sur une base
    mensuelle exacte, un crédit renouvelable sur une base journalière.

--------------------------------------------------------------------------------
POURQUOI `is_tax_exempt: bool` A ÉTÉ REMPLACÉ
--------------------------------------------------------------------------------
La fiscalité de l'épargne n'est pas binaire :

  Livret A / LDDS / Livret Jeune  exonérés d'IR ET de prélèvements sociaux
  LEP                             exonéré, sous condition de revenus annuelle
  PEL ouvert après 2018           PFU 30 % (12,8 % IR + 17,2 % PS)
  Livret bancaire non réglementé  PFU 30 %, ou barème de l'IR sur option
  PEA                             exonéré d'IR après 5 ans, MAIS PS 17,2 % dus
  Assurance-vie                   taux variable selon l'ancienneté du contrat
                                  (seuil 8 ans) et la date des versements

Un booléen rend fausse toute projection *nette* pour la moitié des produits.
`TaxRegime` nomme le régime ; le taux effectif est calculé par le service fiscal,
qui connaît les seuils et les dates.

--------------------------------------------------------------------------------
UN SEUL HISTORIQUE POUR L'ÉPARGNE, LE DÉCOUVERT ET LE PRÊT
--------------------------------------------------------------------------------
`AccountInterestRate.purpose` permet à un même compte de porter plusieurs séries
de taux sans dupliquer la table : un compte courant a un taux créditeur nul et un
taux débiteur de découvert ; un prêt multi-lignes a un taux par tranche. Un prêt
à taux fixe n'est qu'un cas particulier : une seule ligne, `valid_to` NULL.
"""

from __future__ import annotations

import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin
from app.models.types import Money, Rate, sql_enum


class RateType(str, enum.Enum):
    FIXED = "fixed"  # taux contractuel figé
    VARIABLE = "variable"  # révisable (livret réglementé, prêt à taux révisable)
    CAPPED_VARIABLE = "capped_variable"  # variable « capé » : révisable dans une bande (+/- 1 pt, +/- 2 pts)
    PROGRESSIVE = "progressive"  # progressif par palier de durée (compte à terme)


class RatePurpose(str, enum.Enum):
    """À quoi s'applique la ligne de taux. Permet la cohabitation, sur un même
    compte, du taux qui rémunère et du taux qui coûte."""

    CREDIT = "credit"  # taux créditeur : rémunération de l'épargne
    DEBIT = "debit"  # taux débiteur : découvert, agios
    LOAN = "loan"  # taux d'un prêt ou d'une tranche de prêt
    PENALTY = "penalty"  # taux majoré appliqué en cas d'incident


class InterestCalculationMethod(str, enum.Enum):
    """
    Convention de calcul. Contient les usages français et anglo-saxons côte à
    côte : c'est ce champ, et non `country_code`, que lit le moteur de calcul —
    aucune branche « si France » n'existe donc dans le code de calcul.
    """

    FORTNIGHT_RULE = "fortnight_rule"  # règle des quinzaines (livrets réglementés FR)
    DAILY_ACT_365 = "daily_act_365"  # intérêts journaliers, base 365 (usage anglo-saxon courant)
    DAILY_ACT_360 = "daily_act_360"  # base 360 (usage bancaire commercial, money market US)
    MONTHLY_30_360 = "monthly_30_360"  # base 30/360 : amortissement de prêt classique
    MONTHLY_EXACT = "monthly_exact"  # mensuel, mois réels : prêt immobilier FR
    ANNUAL_SIMPLE = "annual_simple"  # intérêts simples annuels (compte à terme court)
    NONE = "none"  # compte non rémunéré : évite un NULL à interpréter


class DayCountConvention(str, enum.Enum):
    ACT_365 = "act_365"
    ACT_360 = "act_360"
    ACT_ACT = "act_act"
    THIRTY_360 = "thirty_360"
    NOT_APPLICABLE = "not_applicable"


class CompoundingFrequency(str, enum.Enum):
    NONE = "none"  # intérêts simples, non capitalisés
    DAILY = "daily"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMI_ANNUAL = "semi_annual"
    ANNUAL = "annual"  # livrets français : capitalisation au 31/12
    AT_MATURITY = "at_maturity"  # compte à terme : tout au terme


class TaxRegime(str, enum.Enum):
    """
    Régime fiscal des produits du compte. Nomme le régime plutôt que d'encoder un
    taux : les taux changent par loi de finances, les régimes bien moins souvent,
    et le calcul dépend de seuils temporels (5 ans PEA, 8 ans assurance-vie) que
    seul un service peut évaluer.
    """

    FULLY_EXEMPT = "fully_exempt"  # exonéré d'IR et de prélèvements sociaux (Livret A, LDDS, LEP)
    SOCIAL_ONLY = "social_only"  # prélèvements sociaux seuls (PEA au-delà de 5 ans)
    FLAT_TAX = "flat_tax"  # PFU / « flat tax » : IR forfaitaire + PS
    PROGRESSIVE_INCOME_TAX = "progressive_income_tax"  # barème de l'IR sur option
    LIFE_INSURANCE = "life_insurance"  # assurance-vie : dépend de l'ancienneté et de la date des versements
    TAX_DEFERRED = "tax_deferred"  # imposition différée à la sortie (PER, 401k, IRA)
    TAX_FREE_WRAPPER = "tax_free_wrapper"  # enveloppe non imposable (ISA, TFSA)
    UNKNOWN = "unknown"  # produit non catalogué : ne bloque rien, désactive les projections nettes


class CeilingBasis(str, enum.Enum):
    """
    Sur quoi porte le plafond d'un produit. Nuance décisive : le plafond du
    Livret A porte sur les VERSEMENTS CUMULÉS, les intérêts capitalisés peuvent
    le dépasser sans clore le compte. Répondre à « peut-on encore verser ? »
    exige donc de savoir quelle assiette compter.
    """

    CONTRIBUTIONS_ONLY = "contributions_only"  # versements cumulés hors intérêts (Livret A, LEP, LDDS)
    TOTAL_BALANCE = "total_balance"  # solde total, intérêts inclus
    ANNUAL_CONTRIBUTIONS = "annual_contributions"  # plafond de versement par année civile (PER, ISA, 401k)
    NOT_APPLICABLE = "not_applicable"


class InterestTerms(Base, TimestampMixin):
    """
    Conditions contractuelles du compte, fixées à l'ouverture (1-1 avec Account).

    Séparé de `AccountInterestRate` parce que la nature des deux données diffère :
    ici la CONVENTION (comment on calcule, quand on capitalise, quelles
    obligations de versement), là le TAUX (combien, sur quelle période). La
    convention d'un produit ne change pas — un PEL garde sa formule toute sa vie —
    tandis que son taux, pour un livret, est révisé deux fois par an.
    """

    __tablename__ = "interest_terms"
    __table_args__ = (
        CheckConstraint(
            "maturity_date IS NULL OR fiscal_start_date IS NULL OR maturity_date >= fiscal_start_date",
            name="ck_interest_terms_maturity_after_fiscal_start",
        ),
        CheckConstraint(
            "capitalization_month_day IS NULL OR capitalization_month_day ~ '^[0-1][0-9]-[0-3][0-9]$'",
            name="ck_interest_terms_capitalization_mmdd",
        ),
        CheckConstraint(
            "minimum_annual_contribution IS NULL OR minimum_annual_contribution >= 0",
            name="ck_interest_terms_min_contribution_non_negative",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    calculation_method: Mapped[InterestCalculationMethod] = mapped_column(
        sql_enum(InterestCalculationMethod, "interest_calculation_method"), nullable=False
    )
    day_count_convention: Mapped[DayCountConvention] = mapped_column(
        sql_enum(DayCountConvention, "day_count_convention"),
        server_default=DayCountConvention.NOT_APPLICABLE.value,
        nullable=False,
    )
    compounding_frequency: Mapped[CompoundingFrequency] = mapped_column(
        sql_enum(CompoundingFrequency, "compounding_frequency"), nullable=False
    )

    # Jour de capitalisation au format "MM-DD" et non une Date : c'est une
    # récurrence annuelle, pas un instant. "12-31" pour les livrets français.
    capitalization_month_day: Mapped[str | None] = mapped_column(String(5), nullable=True)

    # Point de départ de l'antériorité fiscale, distinct de `opening_date` :
    # un PEA transféré d'une banque à une autre conserve son antériorité, et une
    # assurance-vie compte ses 8 ans depuis le premier versement. Sans ce champ,
    # tout calcul d'imposition à la sortie est faux après un transfert.
    fiscal_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Assiette du plafond. Le montant du plafond lui-même est dans
    # `AccountInterestRate.ceiling_amount` car il est historisé (relèvement du
    # plafond du Livret A), alors que l'assiette ne change pas.
    ceiling_basis: Mapped[CeilingBasis] = mapped_column(
        sql_enum(CeilingBasis, "ceiling_basis"),
        server_default=CeilingBasis.NOT_APPLICABLE.value,
        nullable=False,
    )

    # --- Contraintes de versement -------------------------------------------
    # Un PEL impose un versement minimum annuel (sous peine de clôture) et un
    # versement initial minimum ; un PER a un plafond de déduction annuel. Sans
    # ces champs, aucune alerte « il te reste deux mois pour verser » n'est
    # possible, et la clôture surprend l'utilisateur.
    minimum_initial_contribution: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    minimum_annual_contribution: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    maximum_annual_contribution: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # --- Terme et sortie anticipée ------------------------------------------
    # Compte à terme, PEL (durée maximale), PER (blocage jusqu'à la retraite).
    maturity_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Durée minimale de détention avant sortie sans pénalité ni perte d'avantage.
    minimum_holding_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Pénalité de sortie anticipée : soit un taux minoré appliqué
    # rétroactivement, soit une retenue en pourcentage des intérêts.
    early_withdrawal_penalty_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    early_withdrawal_reduced_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)

    # --- Prime d'État (PEL, et équivalents étrangers) -----------------------
    state_bonus_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    state_bonus_cap: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # Le droit à un produit peut être révisé périodiquement : le LEP est soumis à
    # un plafond de revenu vérifié chaque année. Ce drapeau déclenche le rappel ;
    # la date du dernier contrôle évite de le redemander tous les mois.
    requires_annual_eligibility_check: Mapped[bool] = mapped_column(
        Boolean, server_default="false", nullable=False
    )
    last_eligibility_check_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    account: Mapped["Account"] = relationship(back_populates="interest_terms")


class AccountInterestRate(Base, TimestampMixin):
    """
    Historique des taux, jamais un taux courant unique.

    Les livrets réglementés français sont révisés au 1er février et au 1er août :
    sans historique, recalculer les intérêts d'une période passée après une
    révision est impossible. Un prêt à taux fixe est le cas dégénéré — une seule
    ligne, `valid_to` NULL.

    Portée : le compte entier (`tranche_id` NULL) ou une tranche précise d'un prêt
    multi-lignes (PTZ à 0 % + prêt principal à 3,2 %, chacun son taux et sa
    durée, une seule mensualité).
    """

    __tablename__ = "account_interest_rates"
    __table_args__ = (
        CheckConstraint("valid_to IS NULL OR valid_to > valid_from", name="ck_rate_period_valid"),
        CheckConstraint(
            "tier_max_amount IS NULL OR tier_min_amount IS NULL OR tier_max_amount > tier_min_amount",
            name="ck_rate_tier_bounds",
        ),
        CheckConstraint(
            "cap_rate IS NULL OR floor_rate IS NULL OR cap_rate >= floor_rate",
            name="ck_rate_cap_above_floor",
        ),
        # Deux taux de même finalité ne peuvent se chevaucher sur une même portée.
        # Sans cette garantie, deux lignes `valid_to IS NULL` coexistent et le
        # « taux en vigueur » devient indéterminé — bug silencieux qui ne se voit
        # qu'au moment où un intérêt calculé est faux.
        # Exprimé ici en index unique partiel (autogénérable par Alembic) ; la
        # version complète anti-chevauchement (EXCLUDE USING gist) est dans
        # migrations/sql/invariants.sql.
        Index(
            "uq_account_interest_rates_current",
            "account_id",
            "purpose",
            "tranche_id",
            unique=True,
            postgresql_where=text("valid_to IS NULL"),
        ),
        Index("ix_account_interest_rates_account_period", "account_id", "purpose", "valid_from"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)

    # NULL = le taux s'applique au compte entier. Renseigné pour un prêt
    # multi-lignes. Réutiliser cette table plutôt que créer un historique dédié
    # aux tranches évite de dupliquer la logique de période et de révision.
    tranche_id: Mapped[int | None] = mapped_column(
        ForeignKey("loan_tranches.id", ondelete="CASCADE"), nullable=True
    )

    purpose: Mapped[RatePurpose] = mapped_column(
        sql_enum(RatePurpose, "rate_purpose"), server_default=RatePurpose.CREDIT.value, nullable=False
    )

    # Exprimé en décimal : 0.017000 = 1,70 %. Cf. `types.Rate`.
    rate: Mapped[Decimal] = mapped_column(Rate, nullable=False)
    rate_type: Mapped[RateType] = mapped_column(sql_enum(RateType, "rate_type"), nullable=False)

    # Bande d'un taux variable capé : borne les projections d'un prêt révisable
    # au lieu de laisser l'utilisateur simuler un scénario impossible.
    cap_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    floor_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    # Indice de référence d'un taux révisable (EURIBOR_3M, LIVRET_A, IRL...) et
    # marge ajoutée. Chaîne libre pour la même raison que `product_code`.
    reference_index: Mapped[str | None] = mapped_column(String(40), nullable=True)
    index_margin: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)

    # Taux par palier de montant (compte à terme progressif, livret à taux boosté
    # jusqu'à N euros). Bornes NULL = palier non borné de ce côté.
    tier_min_amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    tier_max_amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # Plafond applicable pendant CETTE période. Ici et non sur `Account` car un
    # relèvement de plafond doit rester traçable dans le temps, exactement comme
    # le taux : sans cela, vérifier a posteriori qu'un versement était autorisé
    # devient impossible. L'assiette du plafond est dans
    # `InterestTerms.ceiling_basis`. NULL pour un prêt.
    ceiling_amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # Remplace l'ancien booléen `is_tax_exempt` : cf. en-tête du module.
    tax_regime: Mapped[TaxRegime] = mapped_column(
        sql_enum(TaxRegime, "tax_regime"), server_default=TaxRegime.UNKNOWN.value, nullable=False
    )

    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)  # NULL = en vigueur

    # Origine de la valeur : un taux fixé par décret (livret réglementé) ne se
    # modifie pas à la main, un taux négocié si. Utile pour rafraîchir en masse
    # les taux réglementaires sans écraser les saisies utilisateur.
    is_regulated: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    account: Mapped["Account"] = relationship(back_populates="interest_rates")
    tranche: Mapped["LoanTranche | None"] = relationship(back_populates="interest_rates")
