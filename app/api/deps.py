from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWTError
from pydantic import ValidationError
from redis import Redis
from sqlalchemy.orm import Session
from starlette import status
from app.db.init_redis import redis
from app.db.session import SessionLocal
from app.models.user import User
from app.schemas.token import AccessTokenPayload
from app.utils.redis_service import is_access_token_blacklisted, get_session
from app.utils.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_db():
    """FastAPI dependency — yields a DB session, closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_redis():
    return redis


def get_access_payload(
        credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
        r: Redis = Depends(get_redis),
) -> AccessTokenPayload:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        payload = decode_access_token(credentials.credentials)
    except (ValueError, ValidationError):
        raise unauthorized
    if payload.jti and is_access_token_blacklisted(r, str(payload.jti)):
        raise unauthorized
    session = get_session(r, payload.sid)
    if session is None or session["revoked"]:
        raise unauthorized
    return payload


def get_current_sid(payload: AccessTokenPayload = Depends(get_access_payload)) -> str:
    return payload.sid


def get_current_user(
        payload: AccessTokenPayload = Depends(get_access_payload),
        db: Session = Depends(get_db),
) -> User:
    user = db.get(User, payload.sub)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Could not validate credentials",
                            headers={"WWW-Authenticate": "Bearer"})
    return user
