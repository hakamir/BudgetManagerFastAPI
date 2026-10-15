import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum as SqlEnum,
    ForeignKey,
    Index,
    Numeric,
    String,
    UUID,
    func, text, ForeignKeyConstraint, and_,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.account import Account
    from app.models.user import User

class TransactionKind(str, enum.Enum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        # Serves "transactions of this month". The old composite index on
        # (owner_id, booked_on) is gone with owner_id: ownership now travels
        # through postings -> accounts -> account_holders, so no single index can
        # cover "this user, this period" any more. That is a cost of the posting
        # model, paired with ix_postings_account_transaction below.
        Index("ix_transactions_booked_on", "booked_on"),
        Index("ix_transactions_created_by_id", "created_by_id"),
        # Declared here, not only in the migration that created them: Alembic
        # compares the database against this metadata, so an index it cannot see
        # is an index every future --autogenerate proposes to drop.
        Index(
            "ix_transactions_label_trgm",
            "label",
            postgresql_using="gin",
            postgresql_ops={"label": "gin_trgm_ops"},
        ),
        Index(
            "ix_transactions_description_trgm",
            "description",
            postgresql_using="gin",
            postgresql_ops={"description": "gin_trgm_ops"},
        ),
        Index("ix_transactions_recurring_transaction_id", "recurring_transaction_id"),
        Index("uq_transactions_recurring_booked_on", "recurring_transaction_id", "booked_on", unique=True,
              postgresql_where=text("recurring_transaction_id IS NOT NULL")),
        ForeignKeyConstraint(
            ["sharing_group_id", "sharing_period_id"],
            ["sharing_periods.group_id", "sharing_periods.id"],
            name="fk_transactions_sharing_period",
            ondelete="SET NULL (sharing_period_id)", match="SIMPLE",
        ),
        CheckConstraint("sharing_period_id IS NULL OR sharing_group_id IS NOT NULL",
                        name="ck_transactions_sharing_period_needs_group"),
        CheckConstraint("sharing_group_id IS NULL OR kind = 'expense'",
                        name="ck_transactions_sharing_expense_only"),
        Index("ix_transactions_sharing_group_booked_on", "sharing_group_id", "booked_on",
              postgresql_where=text("sharing_group_id IS NOT NULL")),
        Index("ix_transactions_sharing_period_id", "sharing_period_id",
              postgresql_where=text("sharing_period_id IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    kind: Mapped[TransactionKind] = mapped_column(
        SqlEnum(TransactionKind, name="transaction_kind", values_callable=lambda enum: [e.value for e in enum]),
        nullable=False)

    # ISO 4217. Present to keep amounts unambiguous, not to provide
    # multi-currency: that also needs an exchange rate frozen at booking time.
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    label: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # A calendar day, deliberately not a timestamp: with a timezone-aware
    # DateTime, a transaction booked just after midnight can read as belonging
    # to the previous month and throw off a monthly budget.
    booked_on: Mapped[date] = mapped_column(Date, nullable=False)

    recurring_transaction_id: Mapped[int | None] = mapped_column(ForeignKey("recurring_transactions.id", ondelete="SET NULL"), nullable=True)

    sharing_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("sharing_groups.id", ondelete="RESTRICT"), nullable=True)
    sharing_period_id: Mapped[int | None] = mapped_column(nullable=True)

    sharing_group: Mapped["SharingGroup | None"] = relationship(back_populates="transactions")
    sharing_income_allocations: Mapped[list["SharingIncomeAllocation"]] = relationship(
        back_populates="transaction", cascade="all, delete-orphan", passive_deletes=True)
    # The settlement this transfer records, unless it was canceled: it is then an ordinary transaction again.
    sharing_settlement: Mapped["SharingSettlement | None"] = relationship(
        primaryjoin=lambda: _live_settlement_join(),
        foreign_keys="SharingSettlement.transaction_id", viewonly=True, uselist=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now(), nullable=False)

    created_by: Mapped["User | None"] = relationship(back_populates="created_transactions")
    postings: Mapped[list["Posting"]] = relationship(back_populates="transaction", cascade="all, delete-orphan")
    recurring_transaction: Mapped["RecurringTransaction | None"] = relationship(back_populates="transactions")


class Posting(Base):
    """One leg of a transaction: a signed amount charged to an account or a category.

    Sign convention: amounts are signed and the postings of a transaction sum to
    zero. A 50 EUR expense is -50 on the account and +50 on the category. A
    balance is therefore SUM(amount) over an account, with no CASE WHEN.

    The zero-sum rule spans several rows, so a CHECK constraint cannot express
    it; it is enforced when building a transaction. See ck_posting_account_xor_category
    for the part that *is* expressible per row.
    """

    __tablename__ = "postings"
    __table_args__ = (
        # Exactly one side: a posting hits an account or a category, never both
        # and never neither. Without it, SUM per account and SUM per category can
        # both count the same row.
        CheckConstraint(
            "(account_id IS NOT NULL) <> (category_id IS NOT NULL)",
            name="ck_posting_account_xor_category",
        ),
        # Loading the postings of a transaction happens on every display.
        Index("ix_postings_transaction_id", "transaction_id"),
        # Account balance, and "the transactions of this account": the composite
        # covers the join without going back to the table.
        Index("ix_postings_account_transaction", "account_id", "transaction_id"),
        # Per-category aggregates, i.e. the monthly budget.
        Index("ix_postings_category_id", "category_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True)
    attributed_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)

    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    transaction: Mapped["Transaction"] = relationship(back_populates="postings")
    account: Mapped["Account | None"] = relationship(back_populates="postings")
    category: Mapped["Category | None"] = relationship(back_populates="postings")
    attributed_to: Mapped["User | None"] = relationship(back_populates="attributed_postings")




def _live_settlement_join():
    """Joins a transaction to its sharing settlement, unless that one was cancelled."""
    from app.models.sharing import SharingSettlement, SharingSettlementStatus  # deferred: sharing imports this module

    return and_(
        Transaction.id == SharingSettlement.transaction_id,
        SharingSettlement.status != SharingSettlementStatus.CANCELLED,
    )