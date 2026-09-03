import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum as SqlEnum,
    ForeignKey,
    Index,
    String,
    UUID,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class CategoryType(str, enum.Enum):
    EXPENSE = "expense"
    INCOME = "income"


class CategorySource(str, enum.Enum):
    SYSTEM = "system"
    USER = "user"


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (
        CheckConstraint(
            "(source = 'system' AND owner_id IS NULL) "
            "OR "
            "(source = 'user' AND owner_id IS NOT NULL)",
            name="ck_category_owner_source"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("category_groups.id", ondelete="CASCADE"), nullable=False)
    source: Mapped[CategorySource] = mapped_column(
        SqlEnum(CategorySource, name="category_source", values_callable=lambda enum: [e.value for e in enum]),
        nullable=False)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    icon_id: Mapped[int | None] = mapped_column(ForeignKey("icons.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    group: Mapped["CategoryGroup"] = relationship(back_populates="categories")
    owner: Mapped["User | None"] = relationship(back_populates="categories")
    translations: Mapped[list["CategoryTranslation"]] = relationship(back_populates="category",
                                                                     cascade="all, delete-orphan")
    icon: Mapped["Icon | None"] = relationship(back_populates="categories")
    postings: Mapped[list["Posting"]] = relationship(back_populates="category")


class CategoryTranslation(Base):
    __tablename__ = "category_translations"
    __table_args__ = (
        UniqueConstraint("category_id", "locale", name="uq_category_locale"),
        Index(
            "ix_category_translations_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    locale: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    category: Mapped["Category"] = relationship(back_populates="translations")


class CategoryGroup(Base):
    __tablename__ = "category_groups"
    __table_args__ = (
        CheckConstraint(
            "(source = 'system' AND owner_id IS NULL) "
            "OR "
            "(source = 'user' AND owner_id IS NOT NULL)",
            name="ck_category_group_owner_source",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)
    type: Mapped[CategoryType] = mapped_column(
        SqlEnum(CategoryType, name="category_type", values_callable=lambda enum: [e.value for e in enum]),
        nullable=False)
    icon_id: Mapped[int | None] = mapped_column(ForeignKey("icons.id", ondelete="SET NULL"), nullable=True)
    source: Mapped[CategorySource] = mapped_column(
        SqlEnum(CategorySource, name="category_group_source", values_callable=lambda enum: [e.value for e in enum]),
        nullable=False)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    owner: Mapped["User | None"] = relationship(back_populates="category_groups")

    categories: Mapped[list["Category"]] = relationship(back_populates="group", cascade="all, delete-orphan")
    translations: Mapped[list["CategoryGroupTranslation"]] = relationship(back_populates="group",
                                                                          cascade="all, delete-orphan")
    icon: Mapped["Icon | None"] = relationship(back_populates="groups")


class CategoryGroupTranslation(Base):
    __tablename__ = "category_group_translations"
    __table_args__ = (
        UniqueConstraint("group_id", "locale", name="uq_category_group_locale"),
        Index(
            "ix_category_group_translations_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("category_groups.id", ondelete="CASCADE"), nullable=False)
    locale: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    group: Mapped["CategoryGroup"] = relationship(back_populates="translations")
