"""
Investissement : instruments, positions, opérations, distributions.

--------------------------------------------------------------------------------
POURQUOI CE MODULE EST NÉCESSAIRE
--------------------------------------------------------------------------------
La valeur d'un compte-titres ne se dérive pas d'un flux en euros : elle dépend du
cours du jour. Un compte INVESTMENT dont on ne connaît que les postings ne
renseigne que ses LIQUIDITÉS — pas ce que valent les titres qui s'y trouvent.
Sans ce module, un PEA de 40 000 € s'affiche à 0 €.

--------------------------------------------------------------------------------
DEUX DIMENSIONS QUI NE SE DÉDUISENT PAS L'UNE DE L'AUTRE
--------------------------------------------------------------------------------
    CASH  ce qui est sorti du compte : c'est un `Posting`, en euros. Il porte le
          prix de revient.
    UNITS ce qui est entré en portefeuille : c'est un `Trade`, en quantité et
          prix unitaire.

Un achat de 10 titres à 100 € avec 5 € de frais mobilise les deux :

    Posting  compte PEA          -1005    (liquidités qui sortent)
    Posting  holding AAPL/PEA    +1000    (valeur entrée en portefeuille)
    Posting  catégorie « frais »    +5     (charge réelle)
    ---------------------------------------
    somme                            0     invariant de partie double respecté

    Trade    holding AAPL/PEA, BUY, quantity=10, unit_price=100, fees=5

C'est pour cette raison que `Posting` accepte un `holding_id` comme cible : sans
lui, l'invariant « somme des jambes = 0 » serait faux sur toute opération de
bourse, et il faudrait le désactiver — donc le perdre partout.

--------------------------------------------------------------------------------
ASSURANCE-VIE ET PER
--------------------------------------------------------------------------------
Le contrat est un `Account` (kind = INVESTMENT). Ses SUPPORTS sont des
`Holding` : le fonds euros est un `Instrument` de kind EURO_FUND coté 1,00 — sa
quantité est donc son montant en euros, et son rendement annuel une ligne
`AccountInterestRate` du compte. Les unités de compte sont des instruments
ordinaires. Un ARBITRAGE est une seule `Transaction` portant deux `Trade`
(`ARBITRAGE_OUT` puis `ARBITRAGE_IN`), ce qui garantit qu'il ne peut pas exister
à moitié.

L'antériorité fiscale du contrat (seuil de 8 ans en assurance-vie, de 5 ans pour
le PEA) est portée par `InterestTerms.fiscal_start_date`, distincte de la date
d'ouverture : un PEA transféré d'un établissement à un autre conserve son
antériorité.

Hors périmètre assumé : la clause bénéficiaire, qui est un acte juridique et non
une donnée financière.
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
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import PublicIdMixin, TimestampMixin
from app.models.types import Money, Quantity, Rate, sql_enum


class InstrumentKind(str, enum.Enum):
    EQUITY = "equity"  # action
    ETF = "etf"  # tracker
    MUTUAL_FUND = "mutual_fund"  # OPCVM, SICAV, FCP
    EURO_FUND = "euro_fund"  # fonds euros d'un contrat d'assurance-vie (capital garanti)
    UNIT_LINKED = "unit_linked"  # unité de compte d'un contrat d'assurance-vie
    BOND = "bond"  # obligation
    STRUCTURED = "structured"  # produit structuré
    REIT = "reit"  # SCPI, OPCI, foncière cotée
    DERIVATIVE = "derivative"  # option, warrant, turbo
    CRYPTO = "crypto"
    COMMODITY = "commodity"  # or physique, matière première
    CASH_EQUIVALENT = "cash_equivalent"  # fonds monétaire
    COMPANY_SHARES = "company_shares"  # épargne salariale, actions non cotées, BSPCE
    OTHER = "other"


class TradeSide(str, enum.Enum):
    BUY = "buy"
    SELL = "sell"
    SUBSCRIPTION = "subscription"  # versement sur un support d'assurance-vie / PER
    REDEMPTION = "redemption"  # rachat partiel ou total d'un support
    ARBITRAGE_OUT = "arbitrage_out"  # désinvestissement d'un support (jambe sortante)
    ARBITRAGE_IN = "arbitrage_in"  # réinvestissement sur un autre support (jambe entrante)
    TRANSFER_IN = "transfer_in"  # entrée de titres sans achat (transfert de PEA, donation)
    TRANSFER_OUT = "transfer_out"
    SPLIT = "split"  # division ou regroupement d'actions : la quantité change, pas la valeur
    DIVIDEND_REINVESTMENT = "dividend_reinvestment"


class DistributionKind(str, enum.Enum):
    DIVIDEND = "dividend"
    COUPON = "coupon"  # obligation
    INTEREST = "interest"  # intérêts d'un fonds euros ou monétaire
    RENTAL_INCOME = "rental_income"  # revenu distribué par une SCPI
    CAPITAL_RETURN = "capital_return"  # remboursement de capital (non imposable comme un revenu)
    STAKING_REWARD = "staking_reward"


class PriceSource(str, enum.Enum):
    MANUAL = "manual"  # saisi par l'utilisateur : toujours disponible, jamais bloquant
    PROVIDER = "provider"  # fournisseur de cours automatisé
    STATEMENT = "statement"  # relevé de l'établissement (valorisation officielle)
    ISSUER = "issuer"  # valeur liquidative publiée par la société de gestion


class Instrument(Base, PublicIdMixin, TimestampMixin):
    """
    Un support d'investissement, indépendant du compte qui le détient : le même
    ETF peut se trouver dans un PEA et dans un CTO, et son cours est le même.
    Le mutualiser évite de dupliquer l'historique de cours par compte.
    """

    __tablename__ = "instruments"
    __table_args__ = (
        # L'ISIN identifie un titre de façon internationale. Unique quand il est
        # renseigné, mais nullable : une action non cotée, un support interne
        # d'assureur ou un cryptoactif peuvent ne pas en avoir.
        UniqueConstraint("isin", name="uq_instrument_isin"),
        CheckConstraint("isin IS NULL OR isin ~ '^[A-Z]{2}[A-Z0-9]{9}[0-9]$'", name="ck_instrument_isin_format"),
        CheckConstraint("length(currency) = 3", name="ck_instrument_currency_iso4217"),
        # Le capital d'un fonds euros est garanti par construction ; un tracker,
        # non. Le figer en base évite qu'une projection traite une UC comme du
        # capital garanti.
        CheckConstraint(
            "(kind = 'euro_fund' AND is_capital_guaranteed) OR (kind <> 'euro_fund')",
            name="ck_instrument_euro_fund_is_guaranteed",
        ),
        Index("ix_instruments_symbol", "symbol"),
        Index("ix_instruments_kind", "kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(String(180), nullable=False)
    kind: Mapped[InstrumentKind] = mapped_column(sql_enum(InstrumentKind, "instrument_kind"), nullable=False)

    isin: Mapped[str | None] = mapped_column(String(12), nullable=True)
    symbol: Mapped[str | None] = mapped_column(String(24), nullable=True)  # ticker
    mic: Mapped[str | None] = mapped_column(String(4), nullable=True)  # code place de marché ISO 10383
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    issuer_name: Mapped[str | None] = mapped_column(String(180), nullable=True)

    # Éligibilité aux enveloppes fiscales : un titre non éligible au PEA ne peut
    # pas y être logé, et l'y saisir doit être signalé plutôt que silencieusement
    # accepté puis fiscalement faux.
    is_pea_eligible: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)
    is_pea_pme_eligible: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    is_capital_guaranteed: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    # Frais courants annuels du support, prélevés sur la valeur liquidative donc
    # invisibles dans les transactions. Les stocker est la seule façon de les
    # faire apparaître dans une projection de long terme, où ils pèsent
    # lourdement.
    ongoing_charges_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)
    entry_fee_rate: Mapped[Decimal | None] = mapped_column(Rate, nullable=True)

    # Instrument du référentiel livré (visible de tous) ou créé par un
    # utilisateur (visible de lui seul).
    is_public: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    prices: Mapped[list["InstrumentPrice"]] = relationship(
        back_populates="instrument", order_by="InstrumentPrice.as_of_date", cascade="all, delete-orphan"
    )
    holdings: Mapped[list["Holding"]] = relationship(back_populates="instrument")


class InstrumentPrice(Base):
    """
    Historique de cours. Nécessaire pour valoriser une position à une date passée
    — sans lui, l'évolution d'un portefeuille dans le temps est incalculable et
    seul le solde du jour serait affichable.

    `source` fait partie de la clé d'unicité : le cours de clôture d'un
    fournisseur et la valorisation officielle d'un relevé peuvent différer à la
    même date, et c'est le relevé qui fait foi pour un rapprochement.
    """

    __tablename__ = "instrument_prices"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_instrument_price_non_negative"),
        UniqueConstraint("instrument_id", "as_of_date", "source", name="uq_instrument_price_date_source"),
        Index("ix_instrument_prices_instrument_date", "instrument_id", "as_of_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    instrument_id: Mapped[int] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"), nullable=False
    )

    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    price: Mapped[Decimal] = mapped_column(Money, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    source: Mapped[PriceSource] = mapped_column(
        sql_enum(PriceSource, "instrument_price_source"),
        server_default=PriceSource.MANUAL.value,
        nullable=False,
    )

    instrument: Mapped["Instrument"] = relationship(back_populates="prices")


class Holding(Base, PublicIdMixin, TimestampMixin):
    """
    Position : la détention d'un instrument sur un compte donné. C'est aussi la
    « ligne de support » d'un contrat d'assurance-vie.

    `quantity` et `average_cost` sont dénormalisés — ils se recalculent depuis les
    `Trade`. Ils sont conservés ici parce que la position courante est lue à
    chaque affichage tandis que les trades ne le sont qu'au détail, et parce que
    le prix de revient dépend d'une convention (moyen pondéré, FIFO) qu'on ne
    veut pas rejouer à chaque lecture.

    Conformément à la doctrine du module `account.py`, cette dénormalisation est
    DATÉE : `positions_as_of` dit jusqu'à quel trade les valeurs tiennent compte.
    Une valeur périmée est donc visible, et non silencieusement fausse.
    """

    __tablename__ = "holdings"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_holding_quantity_non_negative"),
        CheckConstraint(
            "average_cost IS NULL OR average_cost >= 0", name="ck_holding_average_cost_non_negative"
        ),
        CheckConstraint(
            "closed_on IS NULL OR closed_on >= opened_on", name="ck_holding_closed_after_opened"
        ),
        # Une seule position ouverte par (compte, instrument) : deux lignes
        # ouvertes pour le même titre sur le même compte rendraient la
        # valorisation ambiguë. Les positions closes sont conservées, d'où l'index
        # partiel plutôt qu'une contrainte d'unicité franche.
        Index(
            "uq_holdings_open",
            "account_id",
            "instrument_id",
            unique=True,
            postgresql_where=text("closed_on IS NULL"),
        ),
        Index("ix_holdings_account", "account_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    instrument_id: Mapped[int] = mapped_column(
        ForeignKey("instruments.id", ondelete="RESTRICT"), nullable=False
    )

    quantity: Mapped[Decimal] = mapped_column(Quantity, server_default="0", nullable=False)

    # Prix de revient unitaire moyen, dans la devise du compte. Base du calcul de
    # la plus-value imposable : il ne peut pas être déduit du cours du jour.
    average_cost: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    # Date du dernier trade pris en compte dans `quantity` / `average_cost`.
    # Rend la péremption de la dénormalisation visible.
    positions_as_of: Mapped[date | None] = mapped_column(Date, nullable=True)

    opened_on: Mapped[date] = mapped_column(Date, nullable=False)
    closed_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    account: Mapped["Account"] = relationship(back_populates="holdings")
    instrument: Mapped["Instrument"] = relationship(back_populates="holdings")
    postings: Mapped[list["Posting"]] = relationship(back_populates="holding")
    trades: Mapped[list["Trade"]] = relationship(
        back_populates="holding", order_by="Trade.trade_date", cascade="all, delete-orphan"
    )
    distributions: Mapped[list["Distribution"]] = relationship(
        back_populates="holding", cascade="all, delete-orphan"
    )


class Trade(Base, PublicIdMixin, TimestampMixin):
    """
    Opération sur titres : la dimension « quantité » de l'événement dont
    `Transaction` porte la dimension « espèces ».

    Rattaché à une `Transaction` — jamais autonome. Un achat qui n'aurait pas sa
    contrepartie en espèces créerait de la valeur ex nihilo et fausserait le
    patrimoine.

    Un arbitrage d'assurance-vie est UNE transaction portant DEUX trades
    (`ARBITRAGE_OUT` sur le support quitté, `ARBITRAGE_IN` sur le support
    rejoint) : l'opération ne peut donc pas exister à moitié.
    """

    __tablename__ = "trades"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_trade_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_trade_unit_price_non_negative"),
        CheckConstraint("fees >= 0", name="ck_trade_fees_non_negative"),
        CheckConstraint("taxes >= 0", name="ck_trade_taxes_non_negative"),
        CheckConstraint(
            "settlement_date IS NULL OR settlement_date >= trade_date",
            name="ck_trade_settlement_after_trade",
        ),
        Index("ix_trades_holding_date", "holding_id", "trade_date"),
        Index("ix_trades_transaction", "transaction_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    holding_id: Mapped[int] = mapped_column(ForeignKey("holdings.id", ondelete="CASCADE"), nullable=False)
    transaction_id: Mapped[int] = mapped_column(
        ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False
    )

    side: Mapped[TradeSide] = mapped_column(sql_enum(TradeSide, "trade_side"), nullable=False)

    quantity: Mapped[Decimal] = mapped_column(Quantity, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Money, nullable=False)

    # Frais et taxes séparés du montant : ce sont des charges réelles qui doivent
    # apparaître dans les statistiques de dépenses, alors que le montant investi
    # n'est qu'un déplacement de patrimoine. Les confondre ferait passer un
    # versement de 10 000 € pour une dépense de 10 000 €.
    fees: Mapped[Decimal] = mapped_column(Money, server_default="0", nullable=False)
    taxes: Mapped[Decimal] = mapped_column(Money, server_default="0", nullable=False)

    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    # Date de négociation vs date de règlement-livraison (J+2 sur actions
    # européennes) : la position existe dès la négociation, les espèces ne partent
    # qu'au règlement.
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    settlement_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    holding: Mapped["Holding"] = relationship(back_populates="trades")
    transaction: Mapped["Transaction"] = relationship(back_populates="trades")


class Distribution(Base, PublicIdMixin, TimestampMixin):
    """
    Revenu distribué par un instrument : dividende, coupon, intérêts d'un fonds
    euros, revenu de SCPI.

    Table distincte de `Transaction` parce que le brut, la retenue à la source et
    le net doivent coexister : un dividende étranger subit une retenue dans le
    pays d'origine, partiellement récupérable en crédit d'impôt. Ne garder que le
    net perdrait définitivement l'information nécessaire à la déclaration.

    `CAPITAL_RETURN` est volontairement dans `DistributionKind` : un remboursement
    de capital n'est pas un revenu, il diminue le prix de revient. Le traiter
    comme un dividende gonflerait les revenus et fausserait la plus-value future.
    """

    __tablename__ = "distributions"
    __table_args__ = (
        CheckConstraint("gross_amount >= 0", name="ck_distribution_gross_non_negative"),
        CheckConstraint("withholding_tax >= 0", name="ck_distribution_withholding_non_negative"),
        CheckConstraint(
            "payment_date IS NULL OR ex_date IS NULL OR payment_date >= ex_date",
            name="ck_distribution_payment_after_ex_date",
        ),
        Index("ix_distributions_holding_date", "holding_id", "payment_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    holding_id: Mapped[int] = mapped_column(ForeignKey("holdings.id", ondelete="CASCADE"), nullable=False)

    # Nullable : un dividende réinvesti automatiquement sans passage par les
    # liquidités n'a pas de transaction en espèces. `is_reinvested` le signale.
    transaction_id: Mapped[int | None] = mapped_column(
        ForeignKey("transactions.id", ondelete="SET NULL"), nullable=True
    )

    kind: Mapped[DistributionKind] = mapped_column(
        sql_enum(DistributionKind, "distribution_kind"), nullable=False
    )

    gross_amount: Mapped[Decimal] = mapped_column(Money, nullable=False)
    withholding_tax: Mapped[Decimal] = mapped_column(Money, server_default="0", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    # Montant unitaire par titre, quand il est publié : permet de recouper le
    # montant reçu avec la quantité détenue et de détecter une position erronée.
    amount_per_unit: Mapped[Decimal | None] = mapped_column(Money, nullable=True)

    ex_date: Mapped[date | None] = mapped_column(Date, nullable=True)  # date de détachement
    payment_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    is_reinvested: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    holding: Mapped["Holding"] = relationship(back_populates="distributions")
    transaction: Mapped["Transaction | None"] = relationship(back_populates="distributions")
