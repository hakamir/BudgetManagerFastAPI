from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.services import users as user_service
from app.schemas.responses.users import UserMeResponse
from app.schemas.user import UpdateProfile
from app.schemas.onboarding import OnboardingStatus
from app.services.onboarding import get_onboarding_status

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