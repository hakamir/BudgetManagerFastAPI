from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.errors import NotFoundError
from app.domain.onboarding import is_profile_complete
from app.models import User, UserProfile
from app.schemas.responses.users import UserMeResponse
from app.schemas.user import UpdateProfile
from app.serializers.users import serialize_user_me
from app.utils.security import hash_password


def create_user(
        db: Session,
        email: str,
        password: str
) -> User:
    user = User(email=email, password_hash=hash_password(password))

    UserProfile(user=user)

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email))


def get_user_me(user: User) -> UserMeResponse:
    """Every user gets a profile at sign-up (create_user); a missing one is reported as not found."""
    if user.profile is None:
        raise NotFoundError("Profile not found")

    return serialize_user_me(user)


def update_user_profile(db: Session, user: User, payload: UpdateProfile) -> UserMeResponse:
    profile = user.profile

    profile.firstname = payload.firstname
    profile.lastname = payload.lastname
    profile.currency = payload.currency
    profile.locale = payload.locale
    profile.timezone = payload.timezone

    profile.is_completed = is_profile_complete(profile.firstname, profile.lastname)

    db.commit()
    db.refresh(user)

    return serialize_user_me(user)