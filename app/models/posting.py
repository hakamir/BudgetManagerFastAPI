from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class Posting(Base):
    __tablename__ = "postings"

    __table_args__ = (
        CheckConstraint("amount <> 0", name="ck_posting_amount_not_zero"),
        CheckConstraint("num_nonnulls(account_id, category_id) = 1", name="ck_posting_exactly_one_target")
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False, index=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True)

    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    account: Mapped["Account | None"] = relationship(back_populates="postings")
    category: Mapped["Category | None"] = relationship(back_populates="postings")
    transaction: Mapped["Transaction"] = relationship(back_populates="postings")
