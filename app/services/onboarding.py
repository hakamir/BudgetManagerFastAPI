from collections.abc import Callable

from sqlalchemy.orm import Session

from app.domain.onboarding import OnboardingStep, is_profile_complete
from app.models import User
from app.repositories import accounts as account_repo
from app.schemas.onboarding import OnboardingStatus


def _profile_step_complete(_db: Session, user: User) -> bool:
    profile = user.profile
    return profile is not None and is_profile_complete(profile.firstname, profile.lastname)


def _account_step_complete(db: Session, user: User) -> bool:
    return account_repo.holds_any_account(db, user.id)


# In the order the user goes through them; every check shares one signature.
ONBOARDING_STEPS: list[tuple[OnboardingStep, Callable[[Session, User], bool]]] = [
    (OnboardingStep.PROFILE, _profile_step_complete),
    (OnboardingStep.ACCOUNT, _account_step_complete),
]


def get_onboarding_status(db: Session, user: User) -> OnboardingStatus:
    completed_steps: list[OnboardingStep] = []
    next_step: OnboardingStep | None = None

    for step, check in ONBOARDING_STEPS:
        if check(db, user):
            completed_steps.append(step)
        elif next_step is None:
            next_step = step

    return OnboardingStatus(completed_steps=completed_steps, next_step=next_step, is_complete=next_step is None)
