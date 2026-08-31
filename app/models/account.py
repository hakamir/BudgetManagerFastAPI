"""
Comptes : le « contenant ». Les mouvements sont dans `transaction.py` (partie
double), les taux dans `interest.py`, les prêts dans `loan.py`, les titres dans
`investment.py`.

--------------------------------------------------------------------------------
CLASSIFICATION : POURQUOI TROIS AXES ET NON UN SEUL ENUM
--------------------------------------------------------------------------------
Un enum unique mélangeait des natures incomparables : `CASH` (support physique),
`CREDIT_CARD` (moyen de paiement), `INVESTMENT` (enveloppe fiscale), `LOAN`
(passif), `REGULATED_SAVINGS` (famille de produits nationale). Conséquence :
chaque produit rencontré (PER, PEE, LOA, wallet crypto) imposait un membre
d'enum et donc une migration — exactement ce que `product_code` cherchait à
éviter.

    nature        ASSET | LIABILITY      -> signe au bilan. Fermé, universel.
    kind          DEPOSITORY | SAVINGS   -> comportement technique du compte.
                  | INVESTMENT | LOAN       Fermé, universel : détermine quelles
                  | CASH | WALLET           extensions (Loan, Holding...) sont
                                            applicables.
    product_code  "LIVRET_A", "PEA"...   -> produit commercial ou réglementaire.
                                            Chaîne libre, propre à un pays.

Un produit inconnu du catalogue ne bloque jamais rien : il est stocké tel quel,
et ses paramètres (taux, plafond, convention de calcul, fiscalité) viennent de
ses propres lignes `AccountInterestRate` / `InterestTerms`. Le catalogue
`app/domain/products/` ne fait que *préremplir* ces lignes.

--------------------------------------------------------------------------------
FRANCE ET RESTE DU MONDE
--------------------------------------------------------------------------------
Aucun modèle ne contient de branche `if country == "FR"`. La spécificité
nationale est portée par trois choses, toutes des *données* :
  - `country_code` + `product_code` sur le compte ;
  - le catalogue déclaratif `app/domain/products/` (plafonds, régime fiscal,
    convention de calcul par produit et par pays) ;
  - des enums de *convention* qui contiennent les cas français ET anglo-saxons
    côte à côte (`InterestCalculationMethod.FORTNIGHT_RULE` vs `DAILY_ACT_365`,
    `LimitWindow.ROLLING_DAYS` vs `CALENDAR_MONTH`, `DebitMode.DEFERRED` vs
    `CREDIT`).
Ajouter la Belgique ou les États-Unis = ajouter un fichier au catalogue, pas
toucher au schéma.

--------------------------------------------------------------------------------
SOLDES : CE QUI EST DÉRIVÉ, CE QUI EST STOCKÉ
--------------------------------------------------------------------------------
Le solde d'un compte est TOUJOURS la somme des `Posting.amount` qui le visent.
Il n'existe aucune colonne `balance` sur `Account`, et le solde d'ouverture est
une transaction `OPENING_BALANCE` comme une autre.

`AccountBalanceSnapshot` n'est pas une exception à cette règle : c'est soit un
arrêté de performance daté (`DERIVED`, recalculable et vérifiable), soit une
valeur *déclarée par l'utilisateur* (`DECLARED`) qui sert de point de
rapprochement — donc une donnée d'entrée, pas un cache.

Doctrine appliquée dans tout le schéma : une valeur dénormalisée n'est admise
que si elle est (a) contrainte par la base, ou (b) datée par un `as_of` qui rend
sa péremption visible. Aucun champ « mis à jour à la main à chaque opération ».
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
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import PublicIdMixin, SoftDeleteMixin, TimestampMixin
from app.models.types import Money, Share, sql_enum


class AccountNature(str, enum.Enum):
    """Signe du compte au bilan. Détermine comment un solde négatif se lit :
    un compte courant à -200 € est à découvert ; un prêt à -95 000 € est normal."""

    ASSET = "asset"  # actif : je possède
    LIABILITY = "liability"  # passif : je dois


class AccountKind(str, enum.Enum):
    """
    Comportement technique du compte, indépendant du pays et du produit.
    C'est ce champ — et non `product_code` — que le code doit tester pour savoir
    quelles extensions sont applicables.
    """

    DEPOSITORY = "depository"  # compte courant / de dépôt : flux, découvert, carte
    SAVINGS = "savings"  # épargne rémunérée : livret réglementé ou non, PEL, CEL
    TERM_DEPOSIT = "term_deposit"  # compte à terme : taux + échéance + pénalité de sortie
    INVESTMENT = "investment"  # PEA, CTO, assurance-vie, PER : porte des Holding
    LOAN = "loan"  # prêt ou crédit renouvelable : porte un Loan
    CASH = "cash"  # espèces, non rattaché à un établissement
    WALLET = "wallet"  # monnaie électronique / crypto / cagnotte


class HolderRole(str, enum.Enum):
    """
    Reflète la distinction juridique française : le titulaire d'un compte joint
    agit seul et est solidairement responsable (découvert compris) ; sur un
    compte indivis toutes les signatures sont requises ; un mandataire
    (procuration) peut transiger sans être propriétaire ni responsable des
    engagements du compte.

    Sans cette distinction, un many-to-many « propriétaire » nu confondrait
    « peut dépenser » et « doit de l'argent en cas de découvert ».

    Ces trois rôles couvrent aussi les usages anglo-saxons : `OWNER` = sole ou
    joint holder, `AUTHORIZED` = authorized user / power of attorney,
    `JOINT_INDIVISION` = tenancy in common (parts nommées).
    """

    OWNER = "owner"  # titulaire unique ou co-titulaire d'un compte joint
    JOINT_INDIVISION = "joint_indivision"  # compte indivis : signatures conjointes requises
    AUTHORIZED = "authorized"  # mandataire : accès sans propriété ni responsabilité du découvert


class BalanceSource(str, enum.Enum):
    DERIVED = "derived"  # calculé depuis les postings, arrêté à une date (performance)
    DECLARED = "declared"  # saisi par l'utilisateur d'après son relevé (rapprochement)
    IMPORTED = "imported"  # fourni par un agrégateur / import de fichier


class Account(Base, PublicIdMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "closing_date IS NULL OR closing_date >= opening_date",
            name="ck_account_closing_after_opening",
        ),
        CheckConstraint("length(currency) = 3", name="ck_account_currency_iso4217"),
        CheckConstraint("length(country_code) = 2", name="ck_account_country_iso3166"),
        # Un prêt est un passif, un livret un actif : la cohérence nature/kind
        # est vérifiable en base et évite qu'un import mal fait produise un prêt
        # « actif » dont le solde se cumulerait au patrimoine au lieu de s'en
        # retrancher.
        CheckConstraint(
            "(kind = 'loan' AND nature = 'liability') OR (kind <> 'loan')",
            name="ck_account_loan_is_liability",
        ),
        # Un compte CASH n'a par définition pas d'établissement ; tout le reste
        # en a un (quitte à être un établissement créé par l'utilisateur).
        CheckConstraint(
            "(kind = 'cash' AND institution_id IS NULL) OR (kind <> 'cash' AND institution_id IS NOT NULL)",
            name="ck_account_institution_matches_kind",
        ),
        Index("ix_accounts_institution", "institution_id"),
        Index(
            "ix_accounts_active",
            "is_active",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    # Nom donné par l'utilisateur. Obligatoire : sans lui, trois comptes chez le
    # même établissement sont indistinguables dans une liste.
    label: Mapped[str] = mapped_column(String(120), nullable=False)

    institution_id: Mapped[int | None] = mapped_column(
        ForeignKey("institutions.id", ondelete="RESTRICT"), nullable=True
    )

    nature: Mapped[AccountNature] = mapped_column(sql_enum(AccountNature, "account_nature"), nullable=False)
    kind: Mapped[AccountKind] = mapped_column(sql_enum(AccountKind, "account_kind"), nullable=False)

    # Code produit : LIVRET_A, LDDS, LEP, PEL, CEL, LIVRET_JEUNE, PEA, PEA_PME,
    # CTO, PER, ASSURANCE_VIE, CAT, ROTH_IRA, ISA, TFSA...
    # Volontairement une chaîne libre et non un enum : les produits varient par
    # pays et par établissement, un enum figé imposerait une migration à chaque
    # nouveau produit rencontré. Le catalogue `app/domain/products/` sait
    # interpréter les codes connus ; un code inconnu reste parfaitement
    # utilisable, seuls les préremplissages ne s'appliquent pas.
    product_code: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # ISO 3166-1 alpha-2. La juridiction du compte : elle détermine quelles
    # règles fiscales et quels plafonds s'appliquent (le LEP n'existe qu'en
    # France, le TFSA qu'au Canada).
    country_code: Mapped[str] = mapped_column(String(2), server_default="FR", nullable=False)

    # ISO 4217. Devise de tenue du compte : tous les `Posting.amount` de ce
    # compte sont exprimés dedans, `Posting.original_*` conserve la devise
    # d'origine de l'opération.
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    # IBAN complet ou masqué selon la politique de stockage ; à chiffrer au
    # niveau applicatif si la valeur complète est conservée, ce n'est pas le rôle
    # de la couche SQLAlchemy. `masked_number` sert l'affichage sans jamais
    # exposer l'IBAN : c'est lui que doivent lire les schémas de réponse.
    iban: Mapped[str | None] = mapped_column(String(34), nullable=True)
    masked_number: Mapped[str | None] = mapped_column(String(34), nullable=True)  # ex: "FR76 •••• 4021"

    opening_date: Mapped[date] = mapped_column(Date, nullable=False)
    closing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    # Un compte peut exister sans peser sur le budget mensuel (un PEA de long
    # terme) ou sans compter dans le patrimoine (un compte suivi pour un tiers).
    # Deux booléens distincts car les deux besoins sont indépendants : sans eux,
    # la seule façon d'exclure un compte des statistiques serait de ne pas le
    # saisir du tout.
    include_in_budget: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)
    include_in_net_worth: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    # Soupape pour les particularités qui ne justifient ni colonne ni table.
    # JSONB et non JSON : indexable (GIN), opérateurs de conteneur, stockage
    # binaire compact.
    #
    # RÈGLE : dès qu'un champ y devient central — lu par un calcul, un filtre ou
    # une alerte — il migre en colonne. Les trois exemples qui vivaient ici
    # (jour de prélèvement carte, débit immédiat/différé, découvert autorisé) ont
    # tous été promus, respectivement dans `PaymentCard.settlement_day`,
    # `PaymentCard.debit_mode` et `AccountOverdraft`. Ce qui reste légitimement
    # ici : numéro de contrat d'assurance, référence agence, notes d'import.
    attributes: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    institution: Mapped["Institution | None"] = relationship(back_populates="accounts")
    holders: Mapped[list["AccountHolder"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )
    postings: Mapped[list["Posting"]] = relationship(back_populates="account")
    interest_terms: Mapped["InterestTerms | None"] = relationship(
        back_populates="account", uselist=False, cascade="all, delete-orphan"
    )
    interest_rates: Mapped[list["AccountInterestRate"]] = relationship(
        back_populates="account",
        order_by="AccountInterestRate.valid_from",
        cascade="all, delete-orphan",
    )
    overdrafts: Mapped[list["AccountOverdraft"]] = relationship(
        back_populates="account",
        order_by="AccountOverdraft.valid_from",
        cascade="all, delete-orphan",
    )
    balance_snapshots: Mapped[list["AccountBalanceSnapshot"]] = relationship(
        back_populates="account",
        order_by="AccountBalanceSnapshot.as_of_date",
        cascade="all, delete-orphan",
    )
    loan: Mapped["Loan | None"] = relationship(
        back_populates="account", uselist=False, cascade="all, delete-orphan"
    )
    holdings: Mapped[list["Holding"]] = relationship(
        back_populates="account", cascade="all, delete-orphan"
    )
    cards: Mapped[list["PaymentCard"]] = relationship(back_populates="account")


class AccountHolder(Base, TimestampMixin):
    """
    Remplace un `owner_id` unique sur `Account` : un compte peut avoir zéro
    titulaire (compte « cash » non nominatif), un, ou plusieurs
    titulaires/mandataires — et cette relation a une histoire (quelqu'un ajouté
    ou retiré d'un compte joint) qu'il faut pouvoir dater plutôt qu'écraser.

    C'est aussi le seul point de vérité pour l'habilitation : « qui a le droit de
    voir et de saisir sur ce compte » se lit ici, jamais sur la transaction.
    """

    __tablename__ = "account_holders"
    __table_args__ = (
        CheckConstraint(
            "removed_on IS NULL OR removed_on >= added_on",
            name="ck_account_holder_removed_after_added",
        ),
        CheckConstraint(
            "ownership_share IS NULL OR (ownership_share > 0 AND ownership_share <= 1)",
            name="ck_account_holder_share_range",
        ),
        # Une part nommée n'a de sens qu'en indivision : sur un compte joint la
        # solidarité est totale et non proportionnelle, y mettre 50 % laisserait
        # croire à une responsabilité limitée à la moitié du découvert.
        CheckConstraint(
            "(role = 'joint_indivision') OR (ownership_share IS NULL)",
            name="ck_account_holder_share_only_indivision",
        ),
        # Un même utilisateur ne peut avoir qu'UN rôle actif sur un compte donné.
        # Index unique partiel : `UniqueConstraint` seul interdirait aussi les
        # rôles historiques (déjà clôturés par `removed_on`), qu'on veut au
        # contraire conserver. Alembic autogénère bien `postgresql_where`.
        Index(
            "uq_account_holders_active",
            "account_id",
            "user_id",
            unique=True,
            postgresql_where=text("removed_on IS NULL"),
        ),
        Index("ix_account_holders_user", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)

    # RESTRICT et non CASCADE : supprimer un utilisateur ne doit pas faire
    # disparaître son lien à un compte joint, ce qui rendrait l'historique du
    # co-titulaire orphelin et inexplicable. La suppression d'un utilisateur
    # passe par l'anonymisation (`app/services/user_anonymization.py`).
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)

    role: Mapped[HolderRole] = mapped_column(sql_enum(HolderRole, "holder_role"), nullable=False)

    # Part de propriété sur un compte indivis (succession, patrimoine net par
    # personne). La somme des parts actives d'un compte doit valoir 1 : c'est une
    # règle inter-lignes, non exprimable en CheckConstraint, appliquée par
    # trigger (voir migrations/sql/invariants.sql).
    ownership_share: Mapped[Decimal | None] = mapped_column(Share, nullable=True)  # ex: 0.50000

    added_on: Mapped[date] = mapped_column(Date, nullable=False)
    removed_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    account: Mapped["Account"] = relationship(back_populates="holders")
    user: Mapped["User"] = relationship(back_populates="account_holdings")


class AccountOverdraft(Base, TimestampMixin):
    """
    Découvert autorisé — sorti du fourre-tout JSON.

    Il y avait trois raisons de le promouvoir en table :
      1. il est lu par des calculs et des alertes (« tu passes sous ton découvert
         autorisé le 24 »), donc il doit être filtrable et indexé ;
      2. il est historisé en pratique — un relèvement temporaire avant un achat
         important est une opération d'agence banale, et écraser la valeur ferait
         mentir tout recalcul de période passée ;
      3. il porte des frais propres, encadrés en France : commission
         d'intervention plafonnée par opération et par mois. Les stocker permet
         de détecter un dépassement de plafond facturé à tort.

    Le taux débiteur n'est pas ici mais dans `AccountInterestRate` avec
    `purpose = DEBIT` : un compte peut ainsi porter simultanément un taux
    créditeur et un taux de découvert, chacun avec son propre historique.
    """

    __tablename__ = "account_overdrafts"
    __table_args__ = (
        CheckConstraint("authorized_limit >= 0", name="ck_overdraft_limit_non_negative"),
        CheckConstraint("valid_to IS NULL OR valid_to > valid_from", name="ck_overdraft_period_valid"),
        Index(
            "uq_account_overdrafts_current",
            "account_id",
            unique=True,
            postgresql_where=text("valid_to IS NULL"),
        ),
        Index("ix_account_overdrafts_account_period", "account_id", "valid_from"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)

    # Montant positif exprimant jusqu'où le solde peut descendre sous zéro :
    # 500 signifie « solde autorisé jusqu'à -500 ». Positif pour que la
    # comparaison avec un plafond de carte ou une alerte reste lisible.
    authorized_limit: Mapped[Decimal] = mapped_column(Money, nullable=False)

    # Commission d'intervention. En France : plafonnée par opération et par mois
    # (montants fixés par décret, donc données et non constantes du code).
    intervention_fee: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    intervention_fee_monthly_cap: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # Un relèvement temporaire se lit à ce drapeau : il ne doit pas servir de
    # base aux projections de long terme.
    is_temporary: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date, nullable=True)  # NULL = en vigueur

    account: Mapped["Account"] = relationship(back_populates="overdrafts")


class AccountBalanceSnapshot(Base, TimestampMixin):
    """
    Solde arrêté à une date. Répond à deux besoins distincts, d'où `source`.

    1. PERFORMANCE (`DERIVED`) — le solde est la somme de tous les postings
       depuis l'ouverture. Sur dix ans d'historique, recalculer cette somme à
       chaque affichage de tableau de bord ne tient pas. Un arrêté mensuel permet
       de repartir du dernier snapshot et de n'agréger que le delta. C'est
       exactement ce que fait un relevé bancaire.

    2. RAPPROCHEMENT (`DECLARED`) — l'utilisateur saisit ce que sa banque
       affiche. L'écart avec le solde dérivé est le seul garde-fou contre une
       transaction oubliée, et c'est la première chose qu'un utilisateur voudra
       vérifier. Sans ce point de comparaison, une saisie manquante reste
       invisible pour toujours.

    Sert aussi de valorisation minimale pour un compte-titres qu'on ne détaille
    pas position par position : sans snapshot, un tel compte n'aurait aucune
    valeur affichable (son solde de postings ne recense que les liquidités).
    """

    __tablename__ = "account_balance_snapshots"
    __table_args__ = (
        # Une source ne peut produire qu'un arrêté par compte et par date ; deux
        # sources peuvent en revanche coexister à la même date — c'est même le
        # cas intéressant, celui où l'on mesure l'écart.
        UniqueConstraint("account_id", "as_of_date", "source", name="uq_balance_snapshot_account_date_source"),
        Index("ix_balance_snapshots_account_date", "account_id", "as_of_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)

    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)

    # Solde comptable à la date, dans la devise du compte. Signé selon la nature
    # du compte : négatif sur un prêt (capital restant dû), négatif sur un compte
    # courant à découvert.
    balance: Mapped[Decimal] = mapped_column(Money, nullable=False)

    # Solde disponible : diffère du comptable dès qu'il y a des opérations
    # autorisées non débitées (carte à débit différé, chèque non encaissé) ou un
    # découvert autorisé. Nullable car toutes les sources ne le fournissent pas.
    available_balance: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    # Valorisation des titres à la date, hors liquidités. Renseignée pour un
    # compte INVESTMENT dont on ne détaille pas les positions, ou en
    # recoupement de la valorisation calculée depuis les Holding.
    securities_value: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    source: Mapped[BalanceSource] = mapped_column(sql_enum(BalanceSource, "balance_source"), nullable=False)

    # Vrai quand l'utilisateur a confirmé que toutes les opérations jusqu'à cette
    # date correspondent à son relevé. Verrouille implicitement la période : une
    # modification antérieure doit invalider le rapprochement plutôt que passer
    # inaperçue.
    is_reconciled: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    statement_reference: Mapped[str | None] = mapped_column(String(60), nullable=True)

    # Écart constaté entre `balance` déclaré et solde dérivé au moment de la
    # saisie. Conservé plutôt que recalculé : c'est la trace de ce que
    # l'utilisateur a vu et accepté à cet instant, elle ne doit pas bouger si
    # l'historique est corrigé ensuite. Le `as_of_date` la rend explicitement
    # datée, conformément à la doctrine du module.
    derived_gap: Mapped[Decimal | None] = mapped_column(Numeric(18, 4), nullable=True)

    account: Mapped["Account"] = relationship(back_populates="balance_snapshots")
