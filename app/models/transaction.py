import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, UUID, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_transaction_amount_positive"),
        # "my transactions for this month, most recent first" is the dominant
        # query of a budget manager.
        Index("ix_transactions_owner_booked_on", "owner_id", "booked_on"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    # Who recorded the transaction. On a shared budget this stays the payer, not
    # "who the expense is owed by" -- that split is a separate concern.
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    # RESTRICT, and not nullable: the category carries the direction of the
    # amount, so an uncategorised transaction could not be budgeted at all.
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False)

    # Always positive. The expense/income direction comes from the category's
    # group type, which keeps "income of -100" unrepresentable. A refund is
    # therefore recorded against an income category.
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    # ISO 4217. Present to keep amounts unambiguous, not to provide
    # multi-currency: that also needs an exchange rate frozen at booking time.
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    label: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # A calendar day, deliberately not a timestamp: with a timezone-aware
    # DateTime, a transaction booked just after midnight can read as belonging
    # to the previous month and throw off a monthly budget.
    booked_on: Mapped[date] = mapped_column(Date, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now(), nullable=False)

    owner: Mapped["User"] = relationship(back_populates="transactions")
    category: Mapped["Category"] = relationship(back_populates="transactions")
