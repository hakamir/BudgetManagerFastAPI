from calendar import monthrange
from datetime import date, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette import status

from app.models import Account, AccountHolder, Category, CategoryGroup
from app.repositories.filters import accessible_category
from app.schemas.analytics import AnalyticsGranularity

FALLBACK_LOCALE = "fr-FR"


def resolve_account_filter(
        db: Session,
        user_id: int,
        account_public_id: UUID | None,
) -> int | None:
    """
    Resolve a public account UUID to its internal ID.

    A supplied but inaccessible account is treated as a 404 instead of being
    silently ignored.
    """
    if account_public_id is None:
        return None

    account_id = db.scalar(
        select(Account.id)
        .join(AccountHolder, AccountHolder.account_id == Account.id)
        .where(
            Account.public_id == account_public_id,
            AccountHolder.user_id == user_id,
        )
    )

    if account_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found",
        )

    return account_id


def resolve_requested_categories(
        db: Session,
        user_id: int,
        category_public_ids: list[UUID] | None,
) -> list[Category]:
    """
    Validate explicitly requested categories.
    Both system categories and categories owned by the current user are accepted.
    Every requested UUID must resolve to an accessible category.
    """
    if not category_public_ids:
        return []

    categories = db.scalars(
        select(Category)
        .where(Category.public_id.in_(category_public_ids))
        .where(accessible_category(user_id))
    ).all()

    found_ids = {category.public_id for category in categories}
    missing = set(category_public_ids) - found_ids

    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    return list(categories)


def resolve_category_group(db: Session, user_id: int, category_group_public_id: UUID) -> CategoryGroup:
    """
    Resolve an accessible category group. System groups are globally accessible, user groups only to their owners.
    """
    group: CategoryGroup | None = db.scalar(
        select(CategoryGroup)
        .where(CategoryGroup.public_id == category_group_public_id,
               ((CategoryGroup.source == "system")
                | (CategoryGroup.owner_id == user_id)),
               )
    )

    if group is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category group not found",
        )

    return group


def parse_analytics_date(
        value: str | None,
        granularity: AnalyticsGranularity,
        *,
        is_end: bool = False,
) -> date | None:
    """Parse a date according to the requested analytics granularity. (day/week: YYYY-MM-DD; month: YYYY-MM; year: YYYY)"""
    if value is None:
        return None

    try:
        match granularity:
            case AnalyticsGranularity.DAY | AnalyticsGranularity.WEEK:
                return date.fromisoformat(value)

            case AnalyticsGranularity.MONTH:
                year, month = map(int, value.split("-"))

                if not 1 <= month <= 12:
                    raise ValueError

                if is_end:
                    return date(year, month, monthrange(year, month)[1])

                return date(year, month, 1)

            case AnalyticsGranularity.YEAR:
                year = int(value)

                if is_end:
                    return date(year, 12, 31)

                return date(year, 1, 1)

    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Invalid date '{value}' for granularity "
                f"'{granularity.value}'"
            ),
        )


_MAX_SPAN_BY_GRANULARITY = {
    AnalyticsGranularity.DAY: timedelta(days=730),
    AnalyticsGranularity.WEEK: timedelta(days=365 * 5),
    AnalyticsGranularity.MONTH: timedelta(days=365 * 10),
    AnalyticsGranularity.YEAR: None,  # no limits
}


def validate_period(
        start: date,
        end: date,
        granularity: AnalyticsGranularity | None = None,
) -> None:
    if start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Analytics start date must be before or equal to end date",
        )

    max_span = _MAX_SPAN_BY_GRANULARITY.get(granularity) if granularity else timedelta(days=730)
    if max_span is not None and (end - start) > max_span:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Requested period exceeds the maximum allowed span for granularity '{granularity.value if granularity else 'unknown'}'",
        )


def previous_period(
        start: date,
        end: date,
        granularity: AnalyticsGranularity | None = None,
) -> tuple[date, date]:
    validate_period(start, end, granularity)

    if granularity == AnalyticsGranularity.MONTH:
        previous_end = start - timedelta(days=1)
        previous_start = previous_end.replace(day=1)
        return previous_start, previous_end

    if granularity == AnalyticsGranularity.YEAR:
        return date(start.year - 1, 1, 1), date(start.year - 1, 12, 31)

    duration = end - start
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - duration
    return previous_start, previous_end
