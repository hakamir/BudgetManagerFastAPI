from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.domain.errors import ConflictError, NotFoundError, InvalidInputError
from app.domain.onboarding import is_profile_complete

from app.models import User

import app.repositories.users as user_repo

from app.schemas.responses.users import UserMeResponse
from app.schemas.user import UpdateProfile, ChangePassword

from app.serializers.users import serialize_user_me
from app.services import avatars

from app.utils.security import dummy_verify, hash_password, verify_password, needs_rehash


def register_user(db: Session, email: str, password: str) -> User:
    if user_repo.find_user_by_email(db, email) is not None:
        raise ConflictError("Email already registered")

    user = user_repo.add_user(db, email, hash_password(password))
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = user_repo.find_user_by_email(db, email)
    if user is None:
        dummy_verify()
        return None
    if not verify_password(user.password_hash, password):
        return None
    if needs_rehash(user.password_hash):       # monte les paramètres Argon2 au fil des logins
        user.password_hash = hash_password(password)
        db.commit()
    return user


def get_user_by_email(db: Session, email: str) -> User | None:
    return user_repo.find_user_by_email(db, email)


def get_user_by_id(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def set_password(db: Session, user: User, new_password: str) -> None:
    user.password_hash = hash_password(new_password)
    db.commit()

def change_password(db: Session, user: User, payload: ChangePassword):
    if not verify_password(user.password_hash, payload.old_password):
        raise InvalidInputError("Current password is incorrect")

    if payload.old_password == payload.new_password:
        raise InvalidInputError("New password must be different")

    set_password(db, user, payload.new_password)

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


def set_user_avatar(db: Session, user: User, upload: UploadFile) -> UserMeResponse:
    webp = avatars.process_avatar(avatars.read_limited(upload.file))

    profile = user.profile
    old_url = profile.avatar_url

    filename = avatars.store_avatar(webp)
    profile.avatar_url = avatars.url_for(filename)
    try:
        db.commit()
    except Exception:
        db.rollback()
        avatars.delete_avatar_file(filename)
        raise

    avatars.delete_avatar_file(old_url)
    db.refresh(user)
    return serialize_user_me(user)


def remove_user_avatar(db: Session, user: User) -> None:
    profile = user.profile
    old_url = profile.avatar_url
    if not old_url:
        return
    profile.avatar_url = None
    db.commit()
    avatars.delete_avatar_file(old_url)