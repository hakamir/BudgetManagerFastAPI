from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User, UserProfile


def find_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def add_user(db: Session, email: str, password_hash: str) -> User:
    """Every user gets an empty profile at sign-up, completed during onboarding."""
    user = User(email=email, password_hash=password_hash)
    UserProfile(user=user)

    db.add(user)
    db.flush()
    return user
