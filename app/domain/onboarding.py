import enum


class OnboardingStep(str, enum.Enum):
    """In the order the user goes through them."""
    PROFILE = "profile"
    ACCOUNT = "account"


def is_profile_complete(firstname: str | None, lastname: str | None) -> bool:
    """Both names given, whitespace alone does not count."""
    return bool(firstname and firstname.strip()) and bool(lastname and lastname.strip())
