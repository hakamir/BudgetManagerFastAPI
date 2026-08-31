"""
Établissements financiers.

Normalisé plutôt que laissé en texte libre sur `Account` : avec une chaîne, trois
comptes chez le même établissement s'écrivent « Crédit Agricole », « credit
agricole » et « CA Ile-de-France », rendant impossible tout regroupement, tout
logo et toute future connexion à un agrégateur (DSP2), qui identifie les banques
par leur BIC.
"""

from __future__ import annotations

import enum

from sqlalchemy import Boolean, CheckConstraint, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import PublicIdMixin, TimestampMixin
from app.models.types import sql_enum


class InstitutionKind(str, enum.Enum):
    BANK = "bank"  # banque de dépôt classique
    ONLINE_BANK = "online_bank"  # banque en ligne (Boursorama, Fortuneo...)
    NEOBANK = "neobank"  # établissement de paiement (Revolut, N26, Nickel)
    BROKER = "broker"  # courtier / teneur de compte-titres
    INSURER = "insurer"  # assureur (assurance-vie, PER)
    CREDIT_INSTITUTION = "credit_institution"  # organisme de crédit (Cofidis, Sofinco)
    CRYPTO_EXCHANGE = "crypto_exchange"
    OTHER = "other"


class Institution(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "institutions"
    __table_args__ = (
        # Le BIC identifie un établissement de façon internationale et stable ;
        # c'est aussi la clé qu'utilisent les agrégateurs bancaires. Unique quand
        # il est renseigné, mais nullable : un courtier crypto ou une caisse
        # locale peuvent ne pas en avoir.
        UniqueConstraint("bic", name="uq_institution_bic"),
        CheckConstraint("length(country_code) = 2", name="ck_institution_country_iso3166"),
        Index("ix_institutions_country_name", "country_code", "name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    kind: Mapped[InstitutionKind] = mapped_column(
        sql_enum(InstitutionKind, "institution_kind"), nullable=False
    )

    # ISO 9362. 8 ou 11 caractères.
    bic: Mapped[str | None] = mapped_column(String(11), nullable=True)
    country_code: Mapped[str] = mapped_column(String(2), server_default="FR", nullable=False)

    logo_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    website_url: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Un établissement créé à la volée par un utilisateur (« ma caisse locale »)
    # ne doit pas apparaître dans l'autocomplétion des autres. Les
    # établissements du référentiel livré ont `is_public = true`.
    is_public: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    accounts: Mapped[list["Account"]] = relationship(back_populates="institution")
