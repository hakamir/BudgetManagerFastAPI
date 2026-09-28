from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User, UserProfile
from app.schemas.responses.profiles import ProfileResponse


def get_user_profile(
        db: Session,
        user: User
) -> ProfileResponse | None:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if not profile:
        return None
    return ProfileResponse(
        firstname=profile.firstname,
        lastname=profile.lastname,
        currency=profile.currency,
        locale=profile.locale,
        timezone=profile.timezone,
        is_completed=profile.is_completed
    )