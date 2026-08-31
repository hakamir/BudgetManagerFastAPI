"""
Prêts et crédits.

--------------------------------------------------------------------------------
POURQUOI UN PRÊT SE DÉCOMPOSE EN TRANCHES
--------------------------------------------------------------------------------
Un prêt immobilier français réel n'est presque jamais une ligne unique. Un plan
de financement courant :

    PTZ                 40 000 €   0,00 %   25 ans   différé total 10 ans
    Prêt principal     180 000 €   3,20 %   20 ans   amortissable
    Prêt Action Logement 20 000 €  1,00 %   15 ans   amortissable

Trois taux, trois durées, trois profils d'amortissement — et UNE SEULE mensualité
prélevée. Avec un `Loan` unique porteur d'un taux et d'une durée, ce cas n'est
pas représentable : il faudrait créer trois comptes et ventiler la mensualité à
la main, ce qui casse le rapprochement bancaire.

    Loan          le CONTRAT : TAEG, frais de dossier, garantie, indemnité de
                  remboursement anticipé, droits de modulation. Ce qui est négocié
                  une fois et s'applique à l'ensemble.
    LoanTranche   les LIGNES : montant, durée, profil d'amortissement, différé.
                  Un prêt classique en a exactement une — le cas simple reste
                  simple, aucune branche conditionnelle nulle part.

--------------------------------------------------------------------------------
LE CAPITAL RESTANT DÛ N'EST PAS UNE COLONNE
--------------------------------------------------------------------------------
L'ancien `Loan.remaining_principal`, « mis à jour à chaque remboursement », était
un second point de vérité sans mécanisme de recalcul : il dérivait
inévitablement (transaction corrigée, remboursement anticipé saisi après coup,
import rejoué), et contredisait la règle du module `account.py` selon laquelle un
solde est toujours dérivé.

Il y a désormais deux valeurs, distinctes et toutes deux vérifiables :

    RÉEL          le solde du compte de prêt = somme des Posting qui le visent.
                  Le déblocage est un posting négatif, chaque part de capital
                  remboursée un posting positif. `AccountBalanceSnapshot` sert
                  d'arrêté daté pour la performance.
    CONTRACTUEL   `LoanScheduleEntry.remaining_principal_after` — ce que
                  l'échéancier prévoyait. L'écart entre les deux est une
                  information utile (avance ou retard), non un bug à masquer.

--------------------------------------------------------------------------------
FRANCE ET AILLEURS
--------------------------------------------------------------------------------
Les champs propres au droit français (indemnité de remboursement anticipé
plafonnée, modulation d'échéance, assurance emprunteur avec quotité, caution vs
hypothèque) sont tous NULLABLE ou porteurs d'un défaut neutre. Un prêt américain
ou britannique se saisit sans eux ; un prêt français les remplit. Aucune branche
nationale dans le code.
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
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import PublicIdMixin, TimestampMixin
from app.models.types import Money, Rate, Share, sql_enum


class LoanType(str, enum.Enum):
    MORTGAGE = "mortgage"  # prêt immobilier
    ZERO_INTEREST = "zero_interest"  # PTZ / prêt à taux zéro
    SUBSIDIZED = "subsidized"  # prêt aidé (Action Logement, prêt employeur, prêt fonctionnaire)
    BRIDGE = "bridge"  # prêt relais
    CONSUMER = "consumer"  # crédit à la consommation
    AUTO = "auto"  # crédit auto, LOA/LLD avec option d'achat
    STUDENT = "student"  # prêt étudiant (souvent avec différé)
    WORKS = "works"  # prêt travaux
    REVOLVING = "revolving"  # crédit renouvelable
    MICROLOAN = "microloan"
    FAMILY = "family"  # prêt entre particuliers
    OTHER = "other"


class AmortizationType(str, enum.Enum):
    AMORTIZING = "amortizing"  # prêt classique : le capital restant dû décroît à chaque échéance
    IN_FINE = "in_fine"  # seuls les intérêts sont payés ; capital remboursé au terme
    REVOLVING = "revolving"  # crédit renouvelable : pas de durée ni de mensualité fixe, un plafond réutilisable
    BULLET = "bullet"  # aucun paiement avant le terme : capital + intérêts capitalisés en une fois
    CONSTANT_PRINCIPAL = "constant_principal"  # amortissement constant : capital fixe, mensualité décroissante


class DeferralType(str, enum.Enum):
    """
    Différé d'amortissement. Fréquent en prêt étudiant et pendant la
    construction d'un bien (déblocages progressifs), et systématique sur un PTZ.
    Sans lui, l'échéancier des premières années est faux.
    """

    NONE = "none"
    PARTIAL = "partial"  # franchise partielle : seuls les intérêts (et l'assurance) sont payés
    TOTAL = "total"  # franchise totale : rien n'est payé, les intérêts sont capitalisés


class GuaranteeType(str, enum.Enum):
    NONE = "none"
    MORTGAGE_LIEN = "mortgage_lien"  # hypothèque
    LENDER_PRIVILEGE = "lender_privilege"  # privilège de prêteur de deniers (PPD)
    MUTUAL_GUARANTEE = "mutual_guarantee"  # caution mutuelle (Crédit Logement, CAMCA...)
    PERSONAL_GUARANTEE = "personal_guarantee"  # caution personnelle
    PLEDGE = "pledge"  # nantissement (d'un contrat d'assurance-vie, de titres)
    OTHER = "other"


class EarlyRepaymentPenaltyKind(str, enum.Enum):
    """
    Indemnité de remboursement anticipé (IRA). En France, plafonnée par le code de
    la consommation au plus petit des deux montants : 3 % du capital restant dû,
    ou six mois d'intérêts sur le capital remboursé. `CAPPED_FR_STANDARD` encode
    ce plafond légal ; les autres membres couvrent les contrats négociés et les
    usages étrangers.
    """

    NONE = "none"  # exonération contractuelle
    CAPPED_FR_STANDARD = "capped_fr_standard"  # min(3 % du CRD, 6 mois d'intérêts)
    PERCENTAGE_OF_OUTSTANDING = "percentage_of_outstanding"
    MONTHS_OF_INTEREST = "months_of_interest"
    FIXED_AMOUNT = "fixed_amount"
    SLIDING_SCALE = "sliding_scale"  # dégressive avec l'ancienneté du prêt


class InsurancePremiumBasis(str, enum.Enum):
    INITIAL_CAPITAL = "initial_capital"  # prime constante, calculée sur le capital emprunté
    REMAINING_CAPITAL = "remaining_capital"  # prime dégressive, recalculée sur le capital restant dû
    FIXED_AMOUNT = "fixed_amount"  # cotisation forfaitaire


class Loan(Base, PublicIdMixin, TimestampMixin):
    """
    Le contrat de prêt. Extension 1-1 de `Account` (kind = LOAN, nature =
    LIABILITY). Les montants, taux et durées sont sur les tranches.
    """

    __tablename__ = "loans"
    __table_args__ = (
        CheckConstraint(
            "application_fees IS NULL OR application_fees >= 0", name="ck_loan_fees_non_negative"
        ),
        CheckConstraint(
            "payment_day_of_month IS NULL OR (payment_day_of_month BETWEEN 1 AND 31)",
            name="ck_loan_payment_day_range",
        ),
        # Un droit de modulation encadré : la borne haute doit dépasser la borne
        # basse, sinon la fourchette proposée à l'utilisateur serait vide.
        CheckConstraint(
            "modulation_max_rate IS NULL OR modulation_min_rate IS NULL "
            "OR modulation_max_rate >= modulation_min_rate",
            name="ck_loan_modulation_bounds",
        ),
        # Cohérence de la nature de l'IRA avec sa valeur : une pénalité en
        # pourcentage sans pourcentage, ou en mois sans nombre de mois, ne serait
        # pas calculable et échouerait au moment de la simulation.
        CheckConstraint(
            "(early_repayment_penalty_kind IN ('none', 'capped_fr_standard', 'sliding_scale')) "
            "OR (early_repayment_penalty_kind = 'percentage_of_outstanding' "
            "AND early_repayment_penalty_rate IS NOT NULL) "
            "OR (early_repayment_penalty_kind = 'months_of_interest' "
            "AND early_repayment_penalty_months IS NOT NULL) "
            "OR (early_repayment_penalty_kind = 'fixed_amount' "
            "AND early_repayment_penalty_amount IS NOT NULL)",
            name="ck_loan_penalty_fields_match_kind",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    loan_type: Mapped[LoanType] = mapped_column(sql_enum(LoanType, "loan_type"), nullable=False)
    contract_reference: Mapped[str | None] = mapped_column(String(60), nullable=True)

    signed_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Nullable, contrairement à la version précédente : un prêt immobilier en
    # phase de déblocage progressif (construction, VEFA) n'a pas encore de date
    # de première échéance au moment où il est saisi. La rendre obligatoire
    # empêchait purement et simplement de créer le prêt.
    first_payment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    payment_day_of_month: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # --- Coût total -----------------------------------------------------------
    # Le TAEG est le seul chiffre légalement comparable entre deux offres : il
    # intègre le taux nominal, l'assurance, les frais de dossier et la garantie.
    # Le taux nominal n'est pas ici mais dans `AccountInterestRate` (par tranche
    # et historisé) : les deux ne se déduisent pas l'un de l'autre.
    apr: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)  # TAEG
    application_fees: Mapped[Decimal | None] = mapped_column(Money, nullable=True)  # frais de dossier
    broker_fees: Mapped[Decimal | None] = mapped_column(Money, nullable=True)  # frais de courtage

    guarantee_type: Mapped[GuaranteeType] = mapped_column(
        sql_enum(GuaranteeType, "loan_guarantee_type"),
        server_default=GuaranteeType.NONE.value,
        nullable=False,
    )
    guarantee_cost: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    # Une caution mutuelle restitue une partie de sa commission au terme du prêt :
    # c'est une recette future que l'utilisateur oublie systématiquement.
    guarantee_refundable_part: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # --- Remboursement anticipé ----------------------------------------------
    early_repayment_penalty_kind: Mapped[EarlyRepaymentPenaltyKind] = mapped_column(
        sql_enum(EarlyRepaymentPenaltyKind, "loan_early_repayment_penalty_kind"),
        server_default=EarlyRepaymentPenaltyKind.CAPPED_FR_STANDARD.value,
        nullable=False,
    )
    early_repayment_penalty_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    early_repayment_penalty_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    early_repayment_penalty_amount: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # --- Droits contractuels sur l'échéance ----------------------------------
    # Modulation (« +/- 30 % de la mensualité une fois par an ») et report
    # d'échéance sont des droits courants en France. Les stocker permet de
    # simuler un scénario réellement autorisé plutôt qu'un scénario théorique :
    # sans eux, l'utilisateur ne peut pas savoir si sa simulation est possible.
    modulation_min_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)  # 0.70 = -30 %
    modulation_max_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)  # 1.30 = +30 %
    modulation_allowed_per_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_deferred_installments: Mapped[int | None] = mapped_column(Integer, nullable=True)
    deferred_installments_used: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)

    # Transférabilité du prêt sur un autre bien : rare mais décisive dans un
    # arbitrage vendre/garder.
    is_transferable: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    account: Mapped["Account"] = relationship(back_populates="loan")
    tranches: Mapped[list["LoanTranche"]] = relationship(
        back_populates="loan", order_by="LoanTranche.id", cascade="all, delete-orphan"
    )
    insurances: Mapped[list["LoanInsurance"]] = relationship(
        back_populates="loan", cascade="all, delete-orphan"
    )


class LoanTranche(Base, TimestampMixin):
    """
    Une ligne du prêt. Un prêt classique en a exactement une.

    Toujours au moins une, jamais zéro : cela évite un `tranche_id` nullable
    partout en aval (échéancier, taux) et donc toute la logique conditionnelle
    qui irait avec. Le cas simple coûte une ligne de plus à la création, et rend
    le cas complexe gratuit.

    Le taux vit dans `AccountInterestRate` (`tranche_id` renseigné,
    `purpose = LOAN`) : un prêt à taux fixe y a une ligne, un prêt révisable
    plusieurs, exactement comme un livret.
    """

    __tablename__ = "loan_tranches"
    __table_args__ = (
        CheckConstraint("principal_amount > 0", name="ck_tranche_principal_positive"),
        CheckConstraint("term_months IS NULL OR term_months > 0", name="ck_tranche_term_positive"),
        CheckConstraint(
            "deferral_months IS NULL OR deferral_months >= 0", name="ck_tranche_deferral_non_negative"
        ),
        # Un crédit renouvelable n'a ni durée ni mensualité fixées à l'avance,
        # seulement un plafond réutilisable ; tout autre profil exige au contraire
        # une durée. Écrit avec les VALEURS de l'enum, ce qui n'a de sens que
        # parce que `sql_enum()` force `values_callable` — sans lui, cette
        # comparaison portait sur 'REVOLVING' et la contrainte rejetait
        # précisément le cas qu'elle devait autoriser.
        CheckConstraint(
            "(amortization_type = 'revolving' AND credit_limit IS NOT NULL) "
            "OR (amortization_type = 'bullet') "
            "OR (amortization_type NOT IN ('revolving', 'bullet') AND term_months IS NOT NULL)",
            name="ck_tranche_fields_match_amortization_type",
        ),
        CheckConstraint(
            "(deferral_type = 'none' AND (deferral_months IS NULL OR deferral_months = 0)) "
            "OR (deferral_type <> 'none' AND deferral_months IS NOT NULL AND deferral_months > 0)",
            name="ck_tranche_deferral_fields_match_type",
        ),
        Index("ix_loan_tranches_loan", "loan_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id", ondelete="CASCADE"), nullable=False)

    label: Mapped[str] = mapped_column(String(80), nullable=False)  # « PTZ », « Prêt principal »
    amortization_type: Mapped[AmortizationType] = mapped_column(
        sql_enum(AmortizationType, "amortization_type"), nullable=False
    )

    principal_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    term_months: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Mensualité contractuelle hors assurance, si elle est connue. Nullable :
    # pour un revolving elle n'existe pas, et pour les autres profils elle est
    # recalculable depuis le capital, le taux et la durée — la stocker sert
    # uniquement à confronter le calcul au contrat, pas à s'y substituer.
    monthly_payment: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # Plafond réutilisable d'un crédit renouvelable ; NULL sinon.
    credit_limit: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    deferral_type: Mapped[DeferralType] = mapped_column(
        sql_enum(DeferralType, "loan_deferral_type"),
        server_default=DeferralType.NONE.value,
        nullable=False,
    )
    deferral_months: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Déblocage des fonds : une VEFA débloque par appels de fonds successifs, et
    # les intérêts intercalaires ne courent que sur le montant déjà versé.
    first_disbursement_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_fully_disbursed: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    # Version courante de l'échéancier. Une modulation ou un report régénère
    # l'échéancier : incrémenter la version conserve l'ancien plutôt que de
    # l'écraser, ce qui permet de montrer « avant / après » et de garder juste
    # tout recalcul de période antérieure.
    current_schedule_revision: Mapped[int] = mapped_column(Integer, server_default="1", nullable=False)

    loan: Mapped["Loan"] = relationship(back_populates="tranches")
    interest_rates: Mapped[list["AccountInterestRate"]] = relationship(back_populates="tranche")
    schedule_entries: Mapped[list["LoanScheduleEntry"]] = relationship(
        back_populates="tranche",
        order_by="LoanScheduleEntry.installment_number",
        cascade="all, delete-orphan",
    )


class LoanInsurance(Base, TimestampMixin):
    """
    Assurance emprunteur (ADI).

    Représente 10 à 30 % de la mensualité d'un prêt immobilier : l'ignorer rend
    fausse toute mensualité affichée et tout TAEG recalculé.

    Une ligne par assuré, avec sa QUOTITÉ — la part du capital qu'il couvre. Deux
    co-emprunteurs se répartissent typiquement 100/0, 50/50 ou 100/100 (les
    quotités peuvent totaliser 200 % : chacun est alors couvert intégralement).
    C'est pourquoi aucune contrainte n'impose une somme de 1.
    """

    __tablename__ = "loan_insurances"
    __table_args__ = (
        CheckConstraint(
            "coverage_share > 0 AND coverage_share <= 1", name="ck_loan_insurance_share_range"
        ),
        UniqueConstraint("loan_id", "insured_user_id", name="uq_loan_insurance_loan_user"),
        Index("ix_loan_insurances_loan", "loan_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    loan_id: Mapped[int] = mapped_column(ForeignKey("loans.id", ondelete="CASCADE"), nullable=False)

    # SET NULL : une assurance dont l'assuré a été anonymisé garde sa valeur
    # économique (la prime continue d'être prélevée) même si la personne n'est
    # plus identifiée dans l'application.
    insured_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    insured_name: Mapped[str | None] = mapped_column(String(160), nullable=True)  # co-emprunteur non utilisateur

    insurer_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    # Une délégation d'assurance (contrat externe, loi Lemoine) est un poste
    # d'économie majeur : le distinguer du contrat groupe de la banque permet de
    # chiffrer le gain d'un changement.
    is_delegated: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    coverage_share: Mapped[Decimal] = mapped_column(Share, nullable=False)  # quotité, ex : 0.50000
    premium_basis: Mapped[InsurancePremiumBasis] = mapped_column(
        sql_enum(InsurancePremiumBasis, "loan_insurance_premium_basis"), nullable=False
    )
    premium_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)  # taux annuel sur l'assiette
    monthly_premium: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # Prime intégrée à l'échéance prélevée, ou prélevée séparément : change la
    # lecture du relevé et le rapprochement.
    is_included_in_payment: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    loan: Mapped["Loan"] = relationship(back_populates="insurances")
    insured_user: Mapped["User | None"] = relationship(back_populates="loan_insurances")


class LoanScheduleEntry(Base):
    """
    Une échéance de l'échéancier, ventilée.

    L'échéancier est un OBJET, pas une formule recalculée à la volée : il est
    contractuel, il survit aux modulations et aux reports, et un remboursement
    anticipé le réécrit. Le recalculer à chaque lecture ferait perdre l'historique
    des révisions et interdirait la comparaison prévu / réalisé.

    `transaction_id` est ce qui rend possible cette comparaison : sans lui, il n'y
    a aucun moyen de dire « l'échéance de mars a bien été prélevée, celle d'avril
    non ».

    `is_contractual` distingue les échéances issues du tableau d'amortissement
    fourni par la banque de celles projetées par l'application (au-delà de la
    prochaine révision d'un taux variable, par exemple). Sans cette distinction,
    une projection s'afficherait avec la même autorité qu'un engagement.
    """

    __tablename__ = "loan_schedule_entries"
    __table_args__ = (
        CheckConstraint("installment_number > 0", name="ck_schedule_installment_positive"),
        CheckConstraint("principal_part >= 0", name="ck_schedule_principal_non_negative"),
        CheckConstraint("interest_part >= 0", name="ck_schedule_interest_non_negative"),
        CheckConstraint(
            "remaining_principal_after >= 0", name="ck_schedule_remaining_non_negative"
        ),
        # Une échéance par (tranche, révision, numéro). `revision` fait partie de
        # la clé : c'est ce qui permet de conserver l'échéancier d'avant une
        # modulation au lieu de l'écraser.
        UniqueConstraint(
            "tranche_id", "revision", "installment_number", name="uq_schedule_tranche_revision_number"
        ),
        Index("ix_schedule_entries_tranche_due", "tranche_id", "revision", "due_date"),
        Index("ix_schedule_entries_transaction", "transaction_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tranche_id: Mapped[int] = mapped_column(
        ForeignKey("loan_tranches.id", ondelete="CASCADE"), nullable=False
    )

    revision: Mapped[int] = mapped_column(Integer, server_default="1", nullable=False)
    installment_number: Mapped[int] = mapped_column(Integer, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)

    # Ventilation. Les quatre parts sommées donnent le montant prélevé pour cette
    # tranche ; leur séparation est indispensable car seuls les intérêts et
    # l'assurance sont des charges — le capital est un transfert de patrimoine.
    # Les confondre gonfle artificiellement les dépenses du mois du montant du
    # capital remboursé.
    principal_part: Mapped[Decimal] = mapped_column(Money, nullable=False)
    interest_part: Mapped[Decimal] = mapped_column(Money, nullable=False)
    insurance_part: Mapped[Decimal] = mapped_column(Money, server_default="0", nullable=False)
    fees_part: Mapped[Decimal] = mapped_column(Money, server_default="0", nullable=False)

    remaining_principal_after: Mapped[Decimal] = mapped_column(Money, nullable=False)

    is_contractual: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)
    is_settled: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    # Rapprochement avec l'opération réellement passée. SET NULL : supprimer une
    # transaction ne doit pas effacer l'échéance contractuelle, qui reste due.
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )

    tranche: Mapped["LoanTranche"] = relationship(back_populates="schedule_entries")
    transaction: Mapped["Transaction | None"] = relationship(back_populates="loan_schedule_entries")
