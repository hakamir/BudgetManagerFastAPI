"""
Taux de change.

================================================================================
LA QUESTION POSÉE : « COMMENT OBTENIR CES INFORMATIONS ? »
================================================================================
Il faut d'abord séparer deux choses que l'on confond spontanément, parce qu'elles
n'ont ni la même source ni le même usage.

--------------------------------------------------------------------------------
1. LE TAUX RÉELLEMENT APPLIQUÉ À UNE OPÉRATION — ON NE LE CALCULE PAS, ON LE LIT
--------------------------------------------------------------------------------
Un paiement de 100 USD débité 94,20 EUR n'a PAS été converti au taux du marché.
La chaîne réelle est :

    taux du réseau carte (Visa / Mastercard, publié à J)
      + marge de l'émetteur, souvent fondue dans le taux
      + commission de change, parfois facturée à part
      = ce que la banque débite

Aucune API publique ne restitue ce taux : il dépend de l'émetteur, du réseau, de
l'heure de compensation et du contrat de la carte. Toute tentative de le
reconstituer produira un écart de quelques centimes à quelques euros — et
l'utilisateur, lui, a le montant exact sous les yeux sur son relevé.

Conséquence pour le modèle : on n'estime rien. On enregistre ce qui a été
constaté, et le taux effectif se DÉDUIT.

    Posting.original_amount   100.0000        ce que l'utilisateur a payé
    Posting.original_currency  USD
    Posting.amount             -94.2000       ce que la banque a débité
    Posting.exchange_rate      0.942000       déduit : amount / original_amount

Cette valeur est un fait historique, jamais recalculé. C'est la raison pour
laquelle `ExchangeRate` ci-dessous ne sert PAS à convertir des transactions.

--------------------------------------------------------------------------------
2. LE TAUX DE RÉFÉRENCE — POUR VALORISER, PAS POUR CONVERTIR
--------------------------------------------------------------------------------
Un taux de marché reste nécessaire pour trois usages, tous prospectifs ou
agrégés :

    valoriser un compte en devise dans le patrimoine total
    valoriser un titre coté en USD dans un CTO tenu en euros
    projeter le coût d'un voyage, en combinaison avec PaymentCard.fx_fee_rate

Sources gratuites et sans clé d'API, par ordre de pertinence pour un usage
européen :

    BCE, taux de référence quotidiens
      https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml
      ~30 devises, publié chaque jour ouvré vers 16 h CET, base EUR.
      Référence officielle, stable, sans authentification. C'est le défaut
      raisonnable pour une application dont les utilisateurs sont français.

    Frankfurter (https://api.frankfurter.dev) — même donnée BCE, en JSON, avec
      historique par date. Pratique pour rattraper un historique.

    Un fournisseur commercial n'apporte de valeur que pour des devises exotiques
      ou un taux intrajournalier — inutile ici.

Points d'attention : la BCE ne publie pas les week-ends ni les jours fériés
(reporter au dernier jour ouvré, d'où l'utilité d'un historique complet en base
plutôt que d'un appel à la demande), et sa base est l'EUR — les paires
non-euro se calculent par triangulation.

--------------------------------------------------------------------------------
3. LES FRAIS DE CHANGE SONT UNE CHARGE, PAS UN TAUX
--------------------------------------------------------------------------------
Quand la banque facture la commission de change séparément (ligne distincte du
relevé), c'est une JAMBE de la transaction, imputée sur une catégorie de frais.
Elle apparaît alors dans les statistiques de dépenses, ce qui est exact — elle
coûte réellement de l'argent :

    compte courant                 -97.15
    catégorie « alimentation »      +94.20     contre-valeur de l'achat
    catégorie « frais de change »    +2.95     la commission
    ------------------------------------------
    somme                             0

Quand elle est fondue dans le taux (cas le plus fréquent), elle n'est pas
isolable : `exchange_rate` la contient, et `PaymentCard.fx_fee_rate` sert à
l'estimer a posteriori pour information — jamais à réécrire l'opération.
"""

from __future__ import annotations

import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base
from app.models.mixins import TimestampMixin
from app.models.types import sql_enum


class RateQuoteKind(str, enum.Enum):
    """
    Nature de la cotation. Deux cotations à la même date ne sont pas
    interchangeables : la référence BCE sert à valoriser, un taux bancaire
    constaté sert à expliquer un écart. Les confondre reviendrait à contredire le
    relevé de l'utilisateur.
    """

    REFERENCE = "reference"  # taux de référence officiel (BCE) : valorisation
    CARD_NETWORK = "card_network"  # taux publié par un réseau carte
    BANK_APPLIED = "bank_applied"  # taux constaté sur un relevé, saisi par l'utilisateur
    MANUAL = "manual"  # saisi à la main : garantit qu'on n'est jamais bloqué hors ligne


class ExchangeRate(Base, TimestampMixin):
    """
    Historique des taux de change. Historique et non « taux du jour » : valoriser
    un patrimoine au 31 décembre dernier exige le taux de ce jour-là, et un appel
    d'API ne le donne pas rétroactivement de façon fiable.

    Ne sert JAMAIS à convertir une transaction passée : cf. section 1 de l'en-tête.
    """

    __tablename__ = "exchange_rates"
    __table_args__ = (
        CheckConstraint("rate > 0", name="ck_exchange_rate_positive"),
        CheckConstraint("base_currency <> quote_currency", name="ck_exchange_rate_distinct_currencies"),
        CheckConstraint("length(base_currency) = 3", name="ck_exchange_rate_base_iso4217"),
        CheckConstraint("length(quote_currency) = 3", name="ck_exchange_rate_quote_iso4217"),
        # `kind` fait partie de la clé : la référence BCE et un taux bancaire
        # constaté coexistent légitimement à la même date, et c'est justement leur
        # écart qui mesure le coût réel du change.
        UniqueConstraint(
            "base_currency", "quote_currency", "as_of_date", "kind", name="uq_exchange_rate_pair_date_kind"
        ),
        Index("ix_exchange_rates_pair_date", "base_currency", "quote_currency", "as_of_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    base_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    quote_currency: Mapped[str] = mapped_column(String(3), nullable=False)

    # Combien d'unités de `quote_currency` pour une unité de `base_currency`.
    # Précision 10 décimales : la triangulation de deux paires (USD -> EUR -> CHF)
    # amplifie les erreurs d'arrondi, et un taux tronqué à 6 décimales produit un
    # écart visible sur une valorisation à six chiffres.
    rate: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False)

    as_of_date: Mapped[date] = mapped_column(Date, nullable=False)
    kind: Mapped[RateQuoteKind] = mapped_column(
        sql_enum(RateQuoteKind, "exchange_rate_kind"),
        server_default=RateQuoteKind.REFERENCE.value,
        nullable=False,
    )

    # Origine exacte : "ecb", "frankfurter", "user"... Permet de purger et de
    # réimporter une source sans toucher aux saisies manuelles.
    source: Mapped[str] = mapped_column(String(40), server_default="ecb", nullable=False)
