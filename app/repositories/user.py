from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.onboarding import is_profile_complete
from app.models import User, UserProfile
from app.schemas.responses.users import UserMeResponse
from app.schemas.user import UpdateProfile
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


def update_user_profile(
    db: Session,
    user: User,
    payload: UpdateProfile,
) -> UserMeResponse:

    profile = user.profile

    profile.firstname = payload.firstname
    profile.lastname = payload.lastname
    profile.currency = payload.currency
    profile.locale = payload.locale
    profile.timezone = payload.timezone

    profile.is_completed = is_profile_complete(profile.firstname, profile.lastname)

    db.commit()
    db.refresh(user)

    return UserMeResponse.model_validate(user)