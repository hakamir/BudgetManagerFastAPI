from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.onboarding import OnboardingStep, is_profile_complete
from app.models import AccountHolder, User
from app.schemas.onboarding import OnboardingStatus


def _profile_step_complete(db: Session, user: User) -> bool:
    profile = user.profile
    return profile is not None and is_profile_complete(profile.firstname, profile.lastname)


def _account_step_complete(db: Session, user: User) -> bool:
    return db.scalar(
        select(AccountHolder.id).where(AccountHolder.user_id == user.id).limit(1)
    ) is not None


ONBOARDING_STEPS: list[tuple[OnboardingStep, Callable[[Session, User], bool]]] = [
    (OnboardingStep.PROFILE, _profile_step_complete),
    (OnboardingStep.ACCOUNT, _account_step_complete),
]


def get_onboarding_status(db: Session, user: User) -> OnboardingStatus:
    completed_steps = []
    next_step = None

    for step, check in ONBOARDING_STEPS:
        if check(db, user):
            completed_steps.append(step)
        elif next_step is None:
            next_step = step

    return OnboardingStatus(completed_steps=completed_steps, next_step=next_step, is_complete=next_step is None)