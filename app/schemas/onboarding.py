from pydantic import BaseModel

from app.repositories.onboarding import OnboardingStep


class OnboardingStatus(BaseModel):
    completed_steps: list[OnboardingStep]
    next_step: OnboardingStep | None
    is_complete: bool
