from sqlalchemy.orm import Session

from app.domain.errors import ConflictError, NotFoundError
from app.domain.onboarding import is_profile_complete

from app.models import User

import app.repositories.users as user_repo

from app.schemas.responses.users import UserMeResponse
from app.schemas.user import UpdateProfile

from app.serializers.users import serialize_user_me

from app.utils.security import dummy_verify, hash_password, verify_password


def register_user(db: Session, email: str, password: str) -> User:
    if user_repo.find_user_by_email(db, email) is not None:
        raise ConflictError("Email already registered")

    user = user_repo.add_user(db, email, hash_password(password))
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    """
    The user matching the credentials, or None. A password is verified even for
    an unknown email, so the response time does not reveal which emails exist.
    """
    user = user_repo.find_user_by_email(db, email)

    if user is None:
        dummy_verify()
        return None

    return user if verify_password(user.password_hash, password) else None


def get_user_me(user: User) -> UserMeResponse:
    """Every user gets a profile at sign-up (add_user); a missing one is reported as not found."""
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
