from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class AccountHolder(Base):
    __tablename__ = "account_holders"

    __table_args__ = (
        UniqueConstraint(
            "account_id",
            "user_id",
            name="uq_account_holder_account_user",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)

    account: Mapped["Account"] = relationship(back_populates="holders")
    user: Mapped["User"] = relationship(back_populates="account_holdings")
