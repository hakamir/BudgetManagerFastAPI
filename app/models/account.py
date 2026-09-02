import enum
from datetime import date

from sqlalchemy import Boolean, CheckConstraint, Date, Index, String, Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class AccountNature(str, enum.Enum):
    ASSET = "asset"
    LIABILITY = "liability"


class AccountKind(str, enum.Enum):
    DEPOSITORY = "depository"
    SAVINGS = "savings"
    TERM_DEPOSIT = "term_deposit"
    INVESTMENT = "investment"
    LOAN = "loan"
    CASH = "cash"
    WALLET = "wallet"


class Account(Base):
    __tablename__ = "accounts"

    __table_args__ = (
        CheckConstraint("closing_date IS NULL OR closing_date >= opening_date",
                        name="ck_account_closing_after_opening"),
        CheckConstraint('length(currency) = 3', name="ck_account_currency_iso4217"),
        Index("ix_accounts_kind", 'kind')
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)

    nature: Mapped[AccountNature] = mapped_column(
        SqlEnum(
            AccountNature,
            name="account_nature",
            values_callable=lambda v: [e.value for e in v]
        ),
        nullable=False)
    kind: Mapped[AccountKind] = mapped_column(
        SqlEnum(
            AccountKind,
            name="account_kind",
            values_callable=lambda v: [e.value for e in v]
        ),
        nullable=False)

    product_code: Mapped[str | None] = mapped_column(String(40), nullable=True)

    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    opening_date: Mapped[date] = mapped_column(Date, nullable=False)
    closing_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, server_default="true", nullable=False)

    holders: Mapped[list["AccountHolder"]] = relationship(back_populates="account", cascade="all, delete-orphan")
    postings: Mapped[list["Posting"]] = relationship(back_populates="account")
