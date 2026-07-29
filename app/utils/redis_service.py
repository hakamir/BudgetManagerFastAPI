from datetime import timedelta
from redis import Redis
from uuid import uuid4
from app.config import settings

REFRESH_TOKEN_PREFIX = "refresh:"
BLACKLIST_PREFIX = "blacklist:"
SESSION_PREFIX = "session:"


def store_session(
        r: Redis,
        session_id: str,
        user_id: int
) -> None:
    key = f"{SESSION_PREFIX}{session_id}"

    r.hset(key, mapping={"user_id": user_id, "revoked": 0})
    r.expire(key, timedelta(days=settings.refresh_token_expires_days))


def get_session(
        r: Redis,
        session_id: str,
) -> dict | None:
    key = f"{SESSION_PREFIX}{session_id}"
    session = r.hgetall(key)
    if not session:
        return None
    return {
        "user_id": int(session[b"user_id"]),
        "revoked": int(session[b"revoked"] == b"1"),
    }


def revoke_session(
        r: Redis,
        session_id: str
) -> None:
    key = f"{SESSION_PREFIX}{session_id}"
    r.hset(key, "revoked", 1)


def store_refresh_token(r: Redis, token: str, user_id: int) -> None:
    key = f"{REFRESH_TOKEN_PREFIX}{token}"
    r.setex(key, timedelta(days=settings.refresh_token_expires_days), str(user_id))


def get_refresh_token(r: Redis, token: str) -> int | None:
    key = f"{REFRESH_TOKEN_PREFIX}{token}"
    value = r.get(key)
    return int(value) if value else None


def revoke_refresh_token(r: Redis, token: str) -> None:
    r.delete(f"{REFRESH_TOKEN_PREFIX}{token}")


def blacklist_access_token(r: Redis, jti_or_token: str, ttl_seconds: int) -> None:
    """Blacklist an access token until its expiration time."""
    key = f"{BLACKLIST_PREFIX}{jti_or_token}"
    r.setex(key, ttl_seconds, "1")


def is_access_token_blacklisted(r: Redis, jti_or_token: str) -> bool:
    """Check if an access token is blacklisted."""
    return r.exists(f"{BLACKLIST_PREFIX}{jti_or_token}") == 1
