import enum
import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, UUID, Enum as SqlEnum, Boolean, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base


class UserRole(str, enum.Enum):
    USER = "user"
    ADMIN = "admin"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SqlEnum(UserRole, name="user_role", values_callable=lambda enum: [e.value for e in enum]),
        default=UserRole.USER, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now(), nullable=False)

    categories: Mapped[list["Category"]] = relationship(back_populates="owner")
    category_groups: Mapped[list["CategoryGroup"]] = relationship(back_populates="owner")
    created_transactions: Mapped[list["Transaction"]] = relationship(back_populates="created_by")
    profile: Mapped["UserProfile"] = relationship(back_populates="user", uselist=False, single_parent=True)
    account_holdings: Mapped[list["AccountHolder"]] = relationship(back_populates="user")
    attributed_postings: Mapped[list["Posting"]] = relationship(back_populates="attributed_to")
    sharing_memberships: Mapped[list["SharingGroupMember"]] = relationship(
        back_populates="user", foreign_keys="SharingGroupMember.user_id")
