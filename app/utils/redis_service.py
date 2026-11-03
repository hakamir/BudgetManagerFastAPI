import time
from datetime import timedelta
from typing import TypedDict, Literal

from redis import Redis
from app.config import settings
import hashlib, secrets

USER_SESSIONS_PREFIX = "user_sessions:"
RESET_PREFIX = "pwd_reset:"
RESET_USER_PREFIX = "pwd_reset_user:"
RESET_TTL_SECONDS = 20 * 60
RESET_EMAIL_COOLDOWN_SECONDS = 45


def _h(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _rt_key(token: str) -> str:
    return f"{REFRESH_TOKEN_PREFIX}{_h(token)}"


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
    idx = f"{USER_SESSIONS_PREFIX}{user_id}"
    ttl = timedelta(days=settings.refresh_token_expires_days)
    now = int(time.time())
    pipe = r.pipeline()
    pipe.hset(key, mapping={"user_id": user_id, "revoked": 0})
    pipe.expire(key, ttl)
    pipe.zremrangebyscore(idx, 0, now)                              # purge expired session
    pipe.zadd(idx, {session_id: now + int(ttl.total_seconds())})    # score = expiration date
    pipe.expire(idx, ttl)
    pipe.execute()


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


def revoke_session(r: Redis, session_id: str) -> None:
    key = f"{SESSION_PREFIX}{session_id}"
    if r.exists(key):
        r.hset(key, "revoked", 1)


def store_refresh_token(r: Redis, token: str, session_id: str) -> None:
    key = _rt_key(token)
    r.hset(key, mapping={"session_id": session_id, "status": ACTIVE})
    r.expire(key, timedelta(days=settings.refresh_token_expires_days))


def get_refresh_token(r: Redis, token: str) -> RefreshTokenData | None:
    key = _rt_key(token)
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
    key = _rt_key(token)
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
        _rt_key(old_token),
        _rt_key(new_token),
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


def acquire_cooldown(r: Redis, key: str, seconds: int) -> bool:
    """True si le cooldown vient d'être posé (action autorisée), False s'il est déjà actif."""
    return bool(r.set(key, 1, nx=True, ex=seconds))


def revoke_all_user_sessions(r: Redis, user_id: int, except_sid: str | None = None) -> None:
    now = int(time.time())
    for sid in r.zrangebyscore(f"{USER_SESSIONS_PREFIX}{user_id}", now, "+inf"):
        if sid != except_sid:
            revoke_session(r, sid)


def create_reset_token(r: Redis, user_id: int) -> str:
    raw = secrets.token_urlsafe(32)
    h = _h(raw)
    old = r.getdel(f"{RESET_USER_PREFIX}{user_id}")
    pipe = r.pipeline()
    if old:
        pipe.delete(f"{RESET_PREFIX}{old}")
    pipe.set(f"{RESET_PREFIX}{h}", user_id, ex=RESET_TTL_SECONDS)
    pipe.set(f"{RESET_USER_PREFIX}{user_id}", h, ex=RESET_TTL_SECONDS)
    pipe.execute()
    return raw


def consume_reset_token(r: Redis, raw: str) -> int | None:
    uid = r.getdel(f"{RESET_PREFIX}{_h(raw)}")
    if uid is None:
        return None
    r.delete(f"{RESET_USER_PREFIX}{uid}")
    return int(uid)


def allow(r: Redis, key: str, limit: int, window: int) -> bool:
    pipe = r.pipeline()
    pipe.incr(key)
    pipe.expire(key, window, nx=True)
    return pipe.execute()[0] <= limit
