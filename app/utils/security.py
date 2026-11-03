from uuid import uuid4
from datetime import datetime, UTC, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
import jwt

from app.config import settings
from app.schemas.token import AccessTokenPayload

ph = PasswordHasher()

_DUMMY_HASH = ph.hash("dummy_password_for_timing_protection")


def hash_password(password: str) -> str:
    """Hash a password with argon2."""
    return ph.hash(password)


def verify_password(hashed: str, plain: str) -> bool:
    """Verify a plain text password against a hashed one."""
    try:
        return ph.verify(hashed, plain)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def dummy_verify() -> None:
    """Run a dummy verification to mitigate timing attacks."""
    verify_password(_DUMMY_HASH, "dummy")


def create_access_token(user_id: int, session_id: str) -> str:
    """Create an access token with the user id and expiration time."""
    jti = str(uuid4())
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "exp": int((now + timedelta(minutes=settings.access_token_expires_minutes)).timestamp()),
        "iat": int(now.timestamp()),
        "jti": jti,
        "sid": session_id,
        "type": "access",
    }
    token = jwt.encode(payload, settings.private_key, algorithm=settings.jwt_algorithm)
    return token


def needs_rehash(hashed: str) -> bool:
    try:
        return ph.check_needs_rehash(hashed)
    except InvalidHashError:
        return False


def decode_access_token(token: str) -> AccessTokenPayload:
    """Decode an access token."""
    try:
        payload = jwt.decode(token, settings.public_key, algorithms=[settings.jwt_algorithm])
        return AccessTokenPayload.model_validate(payload)
    except jwt.exceptions.PyJWTError:
        raise ValueError(f"Invalid token") from None


def create_refresh_token() -> str:
    """Create a refresh token with a UUID4."""
    return str(uuid4())
