from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models import User
from app.schemas.analytics import DashboardAnalyticsResponse, AnalyticsGranularity, CategoryGroupAnalyticsResponse
from app.repositories.analytics import get_dashboard_analytics, get_category_group_analytics

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("/dashboard", response_model=DashboardAnalyticsResponse)
def dashboard_analytics(
        booked_from: date,
        booked_to: date,
        locale: str = Query(default="fr-FR", min_length=2, max_length=5),
        account_public_id: UUID | None = Query(default=None, alias="account"),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return get_dashboard_analytics(
        db=db,
        user_id=current_user.id,
        locale=locale,
        booked_from=booked_from,
        booked_to=booked_to,
        account_public_id=account_public_id,
    )


@router.get("/category-groups/{public_id}", response_model=CategoryGroupAnalyticsResponse)
def category_groups(
        public_id: UUID,
        booked_from: date,
        booked_to: date,
        granularity: AnalyticsGranularity = AnalyticsGranularity.DAY,
        locale: str = Query(default="fr-FR", min_length=2, max_length=5),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return get_category_group_analytics(
        db=db,
        user_id=current_user.id,
        locale=locale,
        category_group_public_id=public_id,
        booked_from=booked_from,
        booked_to=booked_to,
        granularity=granularity,
    )
