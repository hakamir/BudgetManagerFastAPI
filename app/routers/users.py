from fastapi import APIRouter, Depends, BackgroundTasks, HTTPException, UploadFile, File
from redis import Redis
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_current_user, get_db, get_redis
from app.models.user import User
from app.services import users as user_service, mailer
from app.schemas.responses.users import UserMeResponse
from app.schemas.user import UpdateProfile, ChangePassword
from app.schemas.onboarding import OnboardingStatus
from app.services.onboarding import get_onboarding_status
from app.utils.redis_service import allow, revoke_all_user_sessions

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserMeResponse)
def read_current_user(current_user: User = Depends(get_current_user)):
    return user_service.get_user_me(current_user)


@router.put("/me", response_model=UserMeResponse)
def update_current_user(
        payload: UpdateProfile,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return user_service.update_user_profile(db, current_user, payload)


@router.get("/me/onboarding", response_model=OnboardingStatus)
def get_onboarding(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return get_onboarding_status(db, current_user)


@router.patch("/me/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
        payload: ChangePassword,
        background_tasks: BackgroundTasks,
        db: Session = Depends(get_db),
        r: Redis = Depends(get_redis),
        current_user: User = Depends(get_current_user),
):
    user_id = current_user.id
    if not allow(r, f"rl:change-password:user:{user_id}", limit=5, window=3600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests")
    user_service.change_password(db, current_user, payload)
    revoke_all_user_sessions(r, user_id)
    background_tasks.add_task(mailer.send_password_changed, current_user.email)


@router.put("/me/avatar", response_model=UserMeResponse)
def upload_avatar(
        file: UploadFile = File(...),
        db: Session = Depends(get_db),
        r: Redis = Depends(get_redis),
        current_user: User = Depends(get_current_user),
):
    if not allow(r, f"rl:avatar:user:{current_user.id}", limit=10, window=600):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests")
    return user_service.set_user_avatar(db, current_user, file)


@router.delete("/me/avatar", status_code=status.HTTP_204_NO_CONTENT)
def delete_avatar(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    user_service.remove_user_avatar(db, current_user)
