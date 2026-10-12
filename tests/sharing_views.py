from app.schemas.sharing import SharingGroupOut, SharingPeriodOut


def current_period_of(out: SharingGroupOut) -> SharingPeriodOut | None:
    """The period covering today, found in `periods` through `current_period_public_id`."""
    return next((period for period in out.periods if period.public_id == out.current_period_public_id), None)