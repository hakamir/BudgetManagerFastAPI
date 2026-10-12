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
from app.utils.redis_service import is_access_token_blacklisted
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


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
        r: Redis = Depends(get_redis)
) -> User:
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

    jti = payload.jti
    if jti and is_access_token_blacklisted(r, str(jti)):
        raise unauthorized


    user = db.get(User, payload.sub)
    if user is None:
        raise unauthorized

    return user
