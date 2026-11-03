import hashlib
import logging
from datetime import datetime, UTC

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status, Header, BackgroundTasks
from redis import Redis
from sqlalchemy.orm import Session
from uuid import uuid4

from starlette.requests import Request

from app.api.deps import get_db, get_redis
from app.db.session import SessionLocal
from app.services import users as user_service, mailer
from app.schemas.auth import Login, MessageResponse, Register, TokenResponse, ForgotPassword, ResetPassword
from app.utils.redis_service import (
    blacklist_access_token,
    mark_refresh_token_revoked,
    store_refresh_token, get_refresh_token, store_session, get_session, revoke_session, ACTIVE, rotate_refresh_token,
    allow, create_reset_token, consume_reset_token, revoke_all_user_sessions, acquire_cooldown,
    RESET_EMAIL_COOLDOWN_SECONDS,
)
from app.utils.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
)
from app.config import settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

REFRESH_COOKIE_NAME = "refresh_token"

logger = logging.getLogger(__name__)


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
    user_service.register_user(db, email=payload.email, password=payload.password)

    return MessageResponse(message="User created")


@router.post("/login", response_model=TokenResponse)
def login(payload: Login,
          response: Response,
          db: Session = Depends(get_db),
          r: Redis = Depends(get_redis)):
    user = user_service.authenticate(db, payload.email, payload.password)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    session_id = str(uuid4())
    store_session(r, session_id, user.id)
    access_token = create_access_token(user.id, session_id)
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

    access_token = create_access_token(user_id, refresh_data['session_id'])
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
        except ValueError:  # from decode_access_token
            pass

    if not refresh_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token not provided")

    refresh_data = get_refresh_token(r, refresh_token)
    if refresh_data:
        revoke_session(r, refresh_data["session_id"])
    mark_refresh_token_revoked(r, refresh_token)

    return MessageResponse(message="Logged out")


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def forgot_password(
        payload: ForgotPassword,
        request: Request,
        background_tasks: BackgroundTasks,
        r: Redis = Depends(get_redis),
):
    if not allow(r, f"rl:forgot:ip:{_client_ip(request)}", limit=5, window=3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests")

    # All work depending on the existence of the account is done outside the request:
    # same response, same response time, whether the email exists or not.
    background_tasks.add_task(_send_reset_email, r, payload.email.strip().lower())

    return MessageResponse(
        message="If an account exists for this email, a reset link has been sent."
    )


def _send_reset_email(r: Redis, email: str) -> None:
    try:
        email_key = hashlib.sha256(email.encode()).hexdigest()
        if not acquire_cooldown(r, f"rl:forgot:email:{email_key}", RESET_EMAIL_COOLDOWN_SECONDS):
            return  # silent: does not reveal anything and avoids spamming the victim's mailbox

        with SessionLocal() as db:  # session specific to the task
            user = user_service.get_user_by_email(db, email)
            if user is None:
                return
            user_id, user_email = user.id, user.email

        token = create_reset_token(r, user_id)
        link = f"{settings.frontend_url}/reset-password#token={token}"
        mailer.send_password_reset(user_email, link)
    except Exception:
        logger.exception("Failed to send password reset email")


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
        payload: ResetPassword,
        request: Request,
        background_tasks: BackgroundTasks,
        db: Session = Depends(get_db),
        r: Redis = Depends(get_redis),
):
    if not allow(r, f"rl:reset:ip:{_client_ip(request)}", limit=10, window=3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests")

    invalid = HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired token")

    user_id = consume_reset_token(r, payload.token)  # atomic: single usage
    if user_id is None:
        raise invalid

    user = user_service.get_user_by_id(db, user_id)
    if user is None:
        raise invalid

    email = user.email
    user_service.set_password(db, user, payload.new_password)
    revoke_all_user_sessions(r, user_id)  # all devices are logged out

    background_tasks.add_task(mailer.send_password_changed, email)
    return MessageResponse(message="Password updated")
