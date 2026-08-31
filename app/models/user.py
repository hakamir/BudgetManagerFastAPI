"""
Utilisateurs.

--------------------------------------------------------------------------------
POURQUOI AUCUNE CLÉ ÉTRANGÈRE VERS `users` N'EST EN CASCADE
--------------------------------------------------------------------------------
Un `ondelete="CASCADE"` depuis `users` détruisait ses transactions. Sur un compte
JOINT, cela effaçait une partie de l'historique visible par l'autre titulaire — qui
n'a rien demandé — et faussait rétroactivement tous les soldes dérivés, y compris
des périodes déjà rapprochées avec le relevé bancaire.

Les liens vers `users` suivent donc deux règles :

    RESTRICT   pour ce qui structure des données partagées : AccountHolder,
               Category.owner_id, Tag, RecurringRule, Merchant. Un DELETE échoue
               volontairement — la voie normale est l'anonymisation.
    SET NULL   pour ce qui n'est qu'informatif : Transaction.created_by_id,
               Posting.attributed_to_id, PaymentCard.holder_id,
               Attachment.uploaded_by_id. L'opération survit, on perd seulement
               qui l'a saisie.

Seul `user_profiles` reste en CASCADE : il ne contient que des données
personnelles, précisément ce qui doit disparaître.

--------------------------------------------------------------------------------
SUPPRESSION = ANONYMISATION
--------------------------------------------------------------------------------
La procédure est dans `app/services/user_anonymization.py`. Elle remplace les
données personnelles par des valeurs neutres, marque `anonymized_at`, et laisse
intactes toutes les données financières — donc les comptes joints et les budgets
partagés. Le droit à l'effacement est respecté (plus aucune donnée personnelle),
sans détruire l'historique d'un tiers.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.mixins import PublicIdMixin, TimestampMixin
from app.models.types import sql_enum


class UserRole(str, enum.Enum):
    USER = "user"
    ADMIN = "admin"


class User(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (
        # Un compte anonymisé est nécessairement désactivé : laisser un compte
        # anonymisé actif permettrait une connexion sur une identité vidée.
        CheckConstraint(
            "anonymized_at IS NULL OR NOT is_active",
            name="ck_user_anonymized_is_inactive",
        ),
        # L'unicité de l'email doit tolérer les comptes anonymisés : l'anonymisation
        # remplace l'adresse par une valeur technique, et une contrainte d'unicité
        # franche empêcherait de réutiliser une adresse libérée. Index unique
        # partiel sur les seuls comptes vivants.
        Index(
            "uq_users_email_active",
            "email",
            unique=True,
            postgresql_where=text("anonymized_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        sql_enum(UserRole, "user_role"), default=UserRole.USER, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    # Horodatage de l'anonymisation. Distinct d'un `deleted_at` : le compte n'est
    # pas « supprimé mais récupérable », il est définitivement vidé de toute
    # donnée personnelle. Le distinguer évite qu'une restauration accidentelle
    # laisse croire que l'identité est revenue.
    anonymized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    profile: Mapped["UserProfile"] = relationship(
        back_populates="user", uselist=False, single_parent=True, cascade="all, delete-orphan"
    )

    # --- Données structurantes : liens en RESTRICT --------------------------
    account_holdings: Mapped[list["AccountHolder"]] = relationship(back_populates="user")
    categories: Mapped[list["Category"]] = relationship(back_populates="owner")
    category_groups: Mapped[list["CategoryGroup"]] = relationship(back_populates="owner")
    tags: Mapped[list["Tag"]] = relationship(back_populates="owner")
    merchants: Mapped[list["Merchant"]] = relationship(back_populates="owner")
    recurring_rules: Mapped[list["RecurringRule"]] = relationship(back_populates="owner")

    # --- Données informatives : liens en SET NULL --------------------------
    created_transactions: Mapped[list["Transaction"]] = relationship(back_populates="created_by")
    attributed_postings: Mapped[list["Posting"]] = relationship(back_populates="attributed_to")
    cards: Mapped[list["PaymentCard"]] = relationship(back_populates="holder")
    loan_insurances: Mapped[list["LoanInsurance"]] = relationship(back_populates="insured_user")
