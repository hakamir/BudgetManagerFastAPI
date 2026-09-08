from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models import User
from app.repositories.analytics import get_category_analytics, parse_analytics_date
from app.schemas.analytics import AnalyticsGranularity, CategoryGroupAnalytics

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])

@router.get("/categories", response_model=list[CategoryGroupAnalytics])
def category_analytics(
        booked_from: str | None = Query(default=None),
        booked_to: str | None = Query(default=None),
        locale: str = Query(default="fr-FR", min_length=2, max_length=5),
        granularity: AnalyticsGranularity = AnalyticsGranularity.DAY,
        account_public_id: UUID | None = Query(default=None, alias="account"),
        category_group_public_ids: list[UUID] | None = Query(default=None),
        category_public_ids: list[UUID] | None = Query(default=None),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    booked_from_date = parse_analytics_date(booked_from, granularity)
    booked_to_date = parse_analytics_date(booked_to, granularity, is_end=True)
    return get_category_analytics(
        db=db,
        user_id=current_user.id,
        locale=locale,
        booked_from=booked_from_date,
        booked_to=booked_to_date,
        granularity=granularity,
        account_public_id=account_public_id,
        category_group_public_ids=category_group_public_ids,
        category_public_ids=category_public_ids,
    )
