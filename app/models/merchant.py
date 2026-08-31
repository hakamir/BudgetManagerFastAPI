"""
Commerçants.

Normalisé plutôt que laissé dans `Transaction.label` : sur un relevé bancaire le
même commerçant s'écrit « CARREFOUR MARKET 4412 », « CB CARREFOUR 12/03 » et
« CARREFOURMKT PARIS ». Avec du texte libre, la question « combien ai-je dépensé
chez Carrefour cette année ? » est sans réponse, et la catégorisation automatique
n'a rien sur quoi apprendre.
"""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import PublicIdMixin, TimestampMixin


class Merchant(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "merchants"
    __table_args__ = (
        # Même règle que pour les catégories : un commerçant du référentiel livré
        # n'a pas de propriétaire, un commerçant créé par un utilisateur en a un.
        # Sans cette contrainte, un commerçant « système » orphelin ou un
        # commerçant privé sans propriétaire deviendrait visible de tous.
        CheckConstraint(
            "(is_public AND owner_id IS NULL) OR (NOT is_public AND owner_id IS NOT NULL)",
            name="ck_merchant_owner_matches_visibility",
        ),
        # Le nom normalisé (minuscules, sans accents, sans numéro de terminal) est
        # la clé de déduplication. Unique par propriétaire, pour que deux
        # utilisateurs puissent avoir chacun « Boulangerie du coin ».
        UniqueConstraint("owner_id", "normalized_name", name="uq_merchant_owner_normalized_name"),
        Index("ix_merchants_normalized_name", "normalized_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(160), nullable=False)

    # RESTRICT : la suppression d'un utilisateur passe par l'anonymisation, elle
    # ne doit pas emporter les commerçants auxquels des transactions d'un compte
    # joint peuvent encore renvoyer.
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    is_public: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    # Merchant Category Code (ISO 18245), transmis par les réseaux carte. Quand il
    # est disponible, c'est la source de catégorisation la plus fiable — plus que
    # le libellé, qui est du texte saisi par l'accepteur.
    mcc: Mapped[str | None] = mapped_column(String(4), nullable=True)

    # Catégorie appliquée par défaut aux nouvelles transactions de ce commerçant.
    # SET NULL : supprimer une catégorie ne doit pas supprimer le commerçant.
    default_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )

    country_code: Mapped[str | None] = mapped_column(String(2), nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(255), nullable=True)

    owner: Mapped["User | None"] = relationship(back_populates="merchants")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="merchant")
