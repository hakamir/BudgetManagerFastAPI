from fastapi import APIRouter, HTTPException
from fastapi.params import Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.repositories.profile import get_user_profile
from app.repositories.user import update_user_profile
from app.schemas.responses.users import UserMeResponse
from app.schemas.user import UpdateProfile
from app.schemas.onboarding import OnboardingStatus
from app.repositories.onboarding import get_onboarding_status

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("/me", response_model=UserMeResponse)
def read_current_user(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    profile = get_user_profile(db, current_user)
    if profile is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return {
        "public_id": current_user.public_id,
        "email": current_user.email,
        "role": current_user.role,
        "profile": profile
    }


@router.put("/me", response_model=UserMeResponse)
def update_current_user(
        payload: UpdateProfile,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):

    return update_user_profile(db, current_user, payload)


@router.get("/me/onboarding", response_model=OnboardingStatus)
def get_onboarding(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return get_onboarding_status(db, current_user)