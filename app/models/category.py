"""
Catégories : le plan de classement des charges et des produits.

--------------------------------------------------------------------------------
CE QUI A CHANGÉ AVEC LA PARTIE DOUBLE
--------------------------------------------------------------------------------
Une catégorie n'est plus rattachée à la transaction mais à une JAMBE (`Posting`).
Trois conséquences directes :

  - la VENTILATION devient native : un ticket de 105 € porte trois jambes
    catégorisées, sans modèle supplémentaire ;
  - un VIREMENT n'a aucune jambe de catégorie — il n'est ni une charge ni un
    produit, et n'apparaît donc plus dans les statistiques de dépenses ;
  - un REMBOURSEMENT s'impute sur la catégorie de dépense d'origine, en crédit,
    au lieu d'être maquillé en revenu. Le budget « courses » reste juste, ce que
    l'ancien modèle rendait impossible.

Le sens du montant ne vient plus du type de la catégorie mais du SIGNE de la
jambe. `CategoryGroup.type` ne sert plus qu'à la présentation (inverser
l'affichage d'un revenu) et à la validation d'usage — ce qui lève la rigidité de
l'ancien modèle sans rien perdre.

--------------------------------------------------------------------------------
ÉTANCHÉITÉ ENTRE UTILISATEURS
--------------------------------------------------------------------------------
`Posting.category_id` était une clé étrangère nue : rien n'empêchait
l'utilisateur A de référencer une catégorie privée de l'utilisateur B, ce qui
faisait fuir un libellé personnel dans les statistiques d'un tiers.

La contrainte réelle — « la catégorie doit être système, ou appartenir à un
titulaire du compte visé par la transaction » — porte sur plusieurs tables et
n'est pas exprimable en CheckConstraint. Elle est donc appliquée à deux niveaux :

  1. `UniqueConstraint(id, owner_id)` ci-dessous, qui rend la paire
     (catégorie, propriétaire) référençable par clé étrangère composite ;
  2. un trigger de validation en base — voir migrations/sql/invariants.sql — qui
     vérifie l'appartenance à chaque insertion de jambe.

Le service reste la première ligne de défense, mais il n'est plus la seule : un
import direct en base ou un bug de repository ne peut plus percer le cloisonnement.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import PublicIdMixin
from app.models.types import sql_enum


class CategoryType(str, enum.Enum):
    EXPENSE = "expense"
    INCOME = "income"


class CategorySource(str, enum.Enum):
    SYSTEM = "system"
    USER = "user"


class CategoryGroup(Base, PublicIdMixin):
    __tablename__ = "category_groups"
    __table_args__ = (
        CheckConstraint(
            "(source = 'system' AND owner_id IS NULL) "
            "OR "
            "(source = 'user' AND owner_id IS NOT NULL)",
            name="ck_category_group_owner_source",
        ),
        # Rend la paire (groupe, propriétaire) référençable par clé étrangère
        # composite, comme pour `categories`.
        UniqueConstraint("id", "owner_id", name="uq_category_group_id_owner"),
        Index("ix_category_groups_owner", "owner_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[CategoryType] = mapped_column(sql_enum(CategoryType, "category_type"), nullable=False)
    icon_id: Mapped[int | None] = mapped_column(ForeignKey("icons.id", ondelete="SET NULL"), nullable=True)
    source: Mapped[CategorySource] = mapped_column(
        sql_enum(CategorySource, "category_group_source"), nullable=False
    )

    # RESTRICT : la suppression d'un utilisateur passe par l'anonymisation. Un
    # groupe de catégories utilisé par des écritures d'un compte joint doit
    # survivre au départ de son créateur (cf. en-tête de user.py).
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    owner: Mapped["User | None"] = relationship(back_populates="category_groups")
    categories: Mapped[list["Category"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )
    translations: Mapped[list["CategoryGroupTranslation"]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )
    icon: Mapped["Icon | None"] = relationship(back_populates="groups")


class Category(Base, PublicIdMixin):
    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint(
            "(source = 'system' AND owner_id IS NULL) "
            "OR "
            "(source = 'user' AND owner_id IS NOT NULL)",
            name="ck_category_owner_source",
        ),
        # Cf. « ÉTANCHÉITÉ ENTRE UTILISATEURS » en tête de module : sans cette
        # unicité, aucune clé étrangère composite ne peut garantir qu'une
        # catégorie référencée appartient bien à qui l'on croit.
        UniqueConstraint("id", "owner_id", name="uq_category_id_owner"),
        Index("ix_categories_owner", "owner_id"),
        Index("ix_categories_group", "group_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("category_groups.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[CategorySource] = mapped_column(
        sql_enum(CategorySource, "category_source"), nullable=False
    )
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    icon_id: Mapped[int | None] = mapped_column(ForeignKey("icons.id", ondelete="SET NULL"), nullable=True)

    # Une catégorie retirée du choix courant sans être supprimée : les écritures
    # passées continuent d'y renvoyer, et l'historique reste juste. Supprimer une
    # catégorie utilisée est de toute façon refusé par le RESTRICT de
    # `Posting.category_id`.
    is_archived: Mapped[bool] = mapped_column(Boolean, server_default="false", nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    group: Mapped["CategoryGroup"] = relationship(back_populates="categories")
    owner: Mapped["User | None"] = relationship(back_populates="categories")
    translations: Mapped[list["CategoryTranslation"]] = relationship(
        back_populates="category", cascade="all, delete-orphan"
    )
    icon: Mapped["Icon | None"] = relationship(back_populates="categories")

    # Les écritures, et non plus les transactions : c'est le changement induit
    # par la partie double (cf. en-tête).
    postings: Mapped[list["Posting"]] = relationship(back_populates="category")


class CategoryTranslation(Base):
    __tablename__ = "category_translations"
    __table_args__ = (UniqueConstraint("category_id", "locale", name="uq_category_locale"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    locale: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    category: Mapped["Category"] = relationship(back_populates="translations")


class CategoryGroupTranslation(Base):
    __tablename__ = "category_group_translations"
    __table_args__ = (UniqueConstraint("group_id", "locale", name="uq_category_group_locale"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(
        ForeignKey("category_groups.id", ondelete="CASCADE"), nullable=False
    )
    locale: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    group: Mapped["CategoryGroup"] = relationship(back_populates="translations")
