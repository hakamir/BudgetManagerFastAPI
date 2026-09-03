from sqlalchemy import ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class AccountHolder(Base):
    __tablename__ = "account_holders"
    __table_args__ = (
        # Without this, the same user could be registered twice on an account and
        # any JOIN through this table would duplicate every one of its transactions.
        UniqueConstraint("account_id", "user_id", name="uq_account_holder"),
        # Serves "my accounts", on the path of every authenticated request.
        # The unique constraint above already covers lookups by account_id.
        Index("ix_account_holders_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)

    account: Mapped["Account"] = relationship(back_populates="holders")
    user: Mapped["User"] = relationship(back_populates="account_holdings")
