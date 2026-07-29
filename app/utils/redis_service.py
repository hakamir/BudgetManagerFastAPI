from datetime import timedelta
from typing import TypedDict, Literal

from redis import Redis
from app.config import settings

REFRESH_TOKEN_PREFIX = "refresh:"
BLACKLIST_PREFIX = "blacklist:"
SESSION_PREFIX = "session:"
ACTIVE = "active"
REVOKED = "revoked"
ROTATE_REFRESH_TOKEN_SCRIPT = """
local old_token_key = KEYS[1]
local new_token_key = KEYS[2]

local status = redis.call("HGET", old_token_key, "status")

if not status then
    return "NOT_FOUND"
end

if status ~= "active" then
    return "REUSED"
end

local session_id = redis.call("HGET", old_token_key, "session_id")

redis.call("HSET", old_token_key, "status", "revoked")

redis.call("HSET", new_token_key, "session_id", session_id, "status", "active")

local ttl = redis.call("TTL", old_token_key)

if ttl > 0 then
    redis.call("EXPIRE", new_token_key, ttl)
else
    -- pas de TTL trouvé (ne devrait pas arriver) : on retombe sur une expiration par défaut
    redis.call("EXPIRE", new_token_key, ARGV[1])
end

return session_id
"""


class SessionData(TypedDict):
    user_id: int
    revoked: bool

class RefreshTokenData(TypedDict):
    session_id: str
    status: Literal["active", "revoked"]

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
) -> SessionData | None:
    key = f"{SESSION_PREFIX}{session_id}"
    session = r.hgetall(key)
    if not session:
        return None
    return SessionData(
        user_id=int(session["user_id"]),
        revoked=session["revoked"] == "1",
    )


def revoke_session(
        r: Redis,
        session_id: str
) -> None:
    key = f"{SESSION_PREFIX}{session_id}"
    r.hset(key, "revoked", 1)


def store_refresh_token(r: Redis, token: str, session_id: str) -> None:
    key = f"{REFRESH_TOKEN_PREFIX}{token}"
    r.hset(key, mapping={"session_id": session_id, "status": ACTIVE})
    r.expire(key, timedelta(days=settings.refresh_token_expires_days))


def get_refresh_token(r: Redis, token: str) -> RefreshTokenData | None:
    key = f"{REFRESH_TOKEN_PREFIX}{token}"
    refresh = r.hgetall(key)
    if not refresh:
        return None
    return RefreshTokenData(
        session_id=str(refresh["session_id"]),
        status=str(refresh["status"]),
    )


def mark_refresh_token_revoked(
        r: Redis,
        token: str,
) -> None:
    key = f"{REFRESH_TOKEN_PREFIX}{token}"
    if r.exists(key):
        r.hset(key, "status", REVOKED)


def rotate_refresh_token(
        r: Redis,
        old_token: str,
        new_token: str
) -> str:
    fallback_ttl = settings.refresh_token_expires_days * 24 * 60 * 60
    result = r.eval(
        ROTATE_REFRESH_TOKEN_SCRIPT,
        2,
        f"{REFRESH_TOKEN_PREFIX}{old_token}",
        f"{REFRESH_TOKEN_PREFIX}{new_token}",
        fallback_ttl,
    )

    if result == "NOT_FOUND":
        raise ValueError("Refresh token not found")

    if result == "REUSED":
        raise ValueError("Refresh token reused")

    return str(result)


def blacklist_access_token(r: Redis, jti_or_token: str, ttl_seconds: int) -> None:
    """Blacklist an access token until its expiration time."""
    key = f"{BLACKLIST_PREFIX}{jti_or_token}"
    r.setex(key, ttl_seconds, "1")


def is_access_token_blacklisted(r: Redis, jti_or_token: str) -> bool:
    """Check if an access token is blacklisted."""
    return r.exists(f"{BLACKLIST_PREFIX}{jti_or_token}") == 1
