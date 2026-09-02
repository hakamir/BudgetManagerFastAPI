import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, UUID, func, Enum as SqlEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class TransactionKind(str, enum.Enum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"
    REFUND = "refund"
    OTHER = "other"


class TransactionStatus(str, enum.Enum):
    PENDING = "pending"
    BOOKED = "booked"
    CANCELLED = "cancelled"


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_booked_on", "booked_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    # User who created/recorded the transaction.
    # This is not the owner of the money or the account.
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    kind: Mapped[TransactionKind] = mapped_column(SqlEnum(
        TransactionKind,
        name="transaction_kind",
        values_callable=lambda enum: [e.value for e in enum],
    ), nullable=False)

    status: Mapped[TransactionStatus] = mapped_column(SqlEnum(
        TransactionStatus,
        name="transaction_status",
        values_callable=lambda enum: [e.value for e in enum],
    ), server_default=TransactionStatus.BOOKED.value, nullable=False)

    label: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    operation_date: Mapped[date] = mapped_column(Date, nullable=False)
    booked_on: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now(), nullable=False)

    created_by: Mapped["User | None"] = relationship(back_populates="created_transactions")
    postings: Mapped[list["Posting"]] = relationship(back_populates="transaction", cascade="all, delete-orphan")
