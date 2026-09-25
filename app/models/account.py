import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Numeric, String, UUID, func, Enum as SqlEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class AccountStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    label: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)

    # The balance the account already had when it entered the app, deliberately a
    # column and not a transaction: booking it as one would need a category as the
    # counterparty, and the only plausible type is income -- which would inflate
    # every income statistic forever with money the user already had.
    #
    # Signed: a credit card or an overdraft starts negative. An account balance is
    # therefore initial_balance + SUM(postings.amount).
    initial_balance: Mapped[Decimal] = mapped_column(Numeric(18, 4), server_default="0", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    status: Mapped[AccountStatus] = mapped_column(
        SqlEnum(AccountStatus, name="account_status", values_callable=lambda enum: [e.value for e in enum]),
        server_default=AccountStatus.ACTIVE, nullable=False
    )

    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    holders: Mapped[list["AccountHolder"]] = relationship(back_populates="account", cascade="all, delete-orphan")

    # No cascade: an account with history is archived, never deleted. Deleting its
    # postings would leave their transactions unbalanced (sum of amounts != 0).
    postings: Mapped[list["Posting"]] = relationship(back_populates="account")
