from datetime import datetime, UTC

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status, Header
from jose import JWTError
from redis import Redis
from sqlalchemy.orm import Session
from uuid import uuid4
from app.api.deps import get_db, get_redis
from app.repositories.user import get_user_by_email, create_user
from app.schemas.auth import Login, MessageResponse, Register, TokenResponse
from app.utils.redis_service import (
    blacklist_access_token,
    mark_refresh_token_revoked,
    store_refresh_token, get_refresh_token, store_session, get_session, revoke_session, ACTIVE, rotate_refresh_token,
)
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    dummy_verify,
    verify_password,
)
from app.config import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "refresh_token"


def _set_refresh_cookie(response: Response,
                        token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.refresh_cookie_secure,
        samesite=settings.refresh_cookie_samesite,
        max_age=settings.refresh_cookie_max_age,
        path="/api/auth",
    )


@router.post("/register", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def register(payload: Register,
             db: Session = Depends(get_db)):
    if get_user_by_email(db, payload.email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered",
        )

    create_user(db, email=payload.email, password=payload.password)

    return MessageResponse(message="User created")


@router.post("/login", response_model=TokenResponse)
def login(payload: Login,
          response: Response,
          db: Session = Depends(get_db),
          r: Redis = Depends(get_redis)):
    user = get_user_by_email(db, payload.email)

    if not user:
        dummy_verify()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    if not verify_password(user.password_hash, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    session_id = str(uuid4())
    store_session(r, session_id, user.id)
    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token()
    store_refresh_token(r, refresh_token, session_id)
    _set_refresh_cookie(response, refresh_token)

    return TokenResponse(access_token=access_token)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
        response: Response,
        r: Redis = Depends(get_redis),
        refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME)
):
    if not refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not provided",
        )

    refresh_data = get_refresh_token(r, refresh_token)
    if not refresh_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )
    if refresh_data["status"] != ACTIVE:
        revoke_session(r, refresh_data["session_id"])
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected",
        )
    session = get_session(r, refresh_data["session_id"])
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session not found",
        )
    if session["revoked"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session revoked",
        )
    user_id = session["user_id"]
    new_refresh_token = create_refresh_token()
    try:
        rotate_refresh_token(r, refresh_token, new_refresh_token)
    except ValueError as e:
        if str(e) == "Refresh token reused":
            revoke_session(r, refresh_data['session_id'])
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))
    _set_refresh_cookie(response, new_refresh_token)

    access_token = create_access_token(user_id)
    return TokenResponse(access_token=access_token)


@router.post("/logout", response_model=MessageResponse)
def logout(
        response: Response,
        r: Redis = Depends(get_redis),
        refresh_token: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
        authorization: str | None = Header(default=None)
):
    response.delete_cookie(REFRESH_COOKIE_NAME, path="/api/auth")

    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ")
        try:
            payload = decode_access_token(token)
            jti = payload.jti
            expire: int = int(payload.exp.timestamp())
            ttl = max(0, expire - int(datetime.now(UTC).timestamp()))
            if jti and ttl > 0:
                blacklist_access_token(r, jti, ttl)
        except JWTError:
            pass

    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token not provided")

    refresh_data = get_refresh_token(r, refresh_token)
    if refresh_data:
        revoke_session(r, refresh_data["session_id"])
    mark_refresh_token_revoked(r, refresh_token)

    return MessageResponse(message="Logged out")
