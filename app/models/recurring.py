import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, UUID, Enum as SqlEnum, ForeignKey, String, Integer, Date, DateTime, func, \
    Numeric, UniqueConstraint, SmallInteger
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models import TransactionKind


class RecurrenceUnit(str, enum.Enum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


class RecurringTransaction(Base):
    __tablename__ = "recurring_transactions"
    __table_args__ = (
        CheckConstraint("interval_count > 0", name="ck_recurring_interval_positive"),
        Index("ix_recurring_transactions_next_run_on", "next_run_on", "is_active"),
        Index("ix_recurring_transactions_created_by_id", "created_by_id"),
        CheckConstraint("sharing_group_id IS NULL OR kind <> 'transfer'", name="ck_recurring_sharing_not_transfer"),
        Index("ix_recurring_transactions_sharing_group_id", "sharing_group_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    kind: Mapped[TransactionKind] = mapped_column(
        SqlEnum(TransactionKind, name="transaction_kind", values_callable=lambda e: [x.value for x in e]),
        nullable=False,
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    interval_unit: Mapped[RecurrenceUnit] = mapped_column(
        SqlEnum(RecurrenceUnit, name="recurrence_unit", values_callable=lambda e: [x.value for x in e]),
        nullable=False,
    )
    interval_count: Mapped[int] = mapped_column(Integer, server_default="1", nullable=False)

    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    max_occurrences: Mapped[int | None] = mapped_column(Integer, nullable=True)
    occurrences_generated: Mapped[int] = mapped_column(Integer, server_default="0", nullable=False)

    # For month/year: if the date doesn't exist on the month (e.g., 31st of February), the column records the intention
    # to anchor to the last day of the month.
    anchor_to_month_end: Mapped[bool] = mapped_column(server_default="false", nullable=False)

    next_run_on: Mapped[date] = mapped_column(Date, nullable=False)
    last_generated_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(server_default="true", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now(), nullable=False)

    created_by: Mapped["User | None"] = relationship()
    postings: Mapped[list["RecurringPosting"]] = relationship(back_populates="recurring_transaction",
                                                              cascade="all, delete-orphan")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="recurring_transaction")
    revisions: Mapped[list["RecurringTransactionRevision"]] = relationship(back_populates="recurring_transaction",
                                                                           cascade="all, delete-orphan",
                                                                           order_by="RecurringTransactionRevision.effective_from",
                                                                           )
    sharing_group_id: Mapped[int | None] = mapped_column(
        ForeignKey("sharing_groups.id", ondelete="RESTRICT"), nullable=True)
    sharing_group: Mapped["SharingGroup | None"] = relationship()


class RecurringPosting(Base):
    __tablename__ = "recurring_postings"
    __table_args__ = (
        CheckConstraint(
            "(account_id IS NOT NULL) <> (category_id IS NOT NULL)",
            name="ck_recurring_posting_account_xor_category",
        ),
        Index("ix_recurring_postings_recurring_transaction_id", "recurring_transaction_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    recurring_transaction_id: Mapped[int] = mapped_column(
        ForeignKey("recurring_transactions.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True)
    attributed_to_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)

    sign: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # +1 or -1

    recurring_transaction: Mapped["RecurringTransaction"] = relationship(back_populates="postings")
    account: Mapped["Account | None"] = relationship()
    category: Mapped["Category | None"] = relationship()
    attributed_to: Mapped["User | None"] = relationship()


class RecurringTransactionRevision(Base):
    __tablename__ = "recurring_transaction_revisions"
    __table_args__ = (
        # One revision per day per rule: a second change the same day must update the existing revision, not create a second one
        UniqueConstraint("recurring_transaction_id", "effective_from", name="uq_recurring_revision_effective_from"),
        Index("ix_recurring_revisions_recurring_id_effective_from", "recurring_transaction_id", "effective_from"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    recurring_transaction_id: Mapped[int] = mapped_column(ForeignKey("recurring_transactions.id", ondelete="CASCADE"),
                                                          nullable=False)

    # Inclusive: apply on all occurrences where booked_on >= effective_from (and < effective_from of the next revision)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)

    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    recurring_transaction: Mapped["RecurringTransaction"] = relationship(back_populates="revisions")
    created_by: Mapped["User | None"] = relationship()
