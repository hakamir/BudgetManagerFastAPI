from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class Icon(Base):
    __tablename__ = "icons"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    src: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)

    categories: Mapped[list["Category"]] = relationship(back_populates="icon")
    groups: Mapped[list["CategoryGroup"]] = relationship(back_populates="icon")