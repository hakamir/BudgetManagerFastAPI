from datetime import date

from sqlalchemy.orm import Session

from app.schemas.sharing import SharingGroupOut
import app.repositories.sharing as sharing_repo
from app.serializers.sharing import serialize_sharing_group


def list_sharing_groups(
        db: Session,
        user_id: int,
        today: date | None = None
) -> list[SharingGroupOut]:
    today = today or date.today()

    groups = sharing_repo.list_accessible_sharing_groups(db, user_id)

    if not groups:
        return []

    current_periods = sharing_repo.load_current_periods(db, [group.id for group in groups], today)

    paid_totals= sharing_repo.load_paid_totals(db, [period.id for period in current_periods.values()])

    return [serialize_sharing_group(
        group=group,
        current_period=current_periods.get(group.id),
        paid_by_member=paid_totals.get(current_periods[group.id].id, {}) if group.id in current_periods else {},
        today=today,
        current_user_id=user_id,
    ) for group in groups]
