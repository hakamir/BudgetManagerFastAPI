"""Analytics periods: validation, comparison period and time buckets."""
import enum
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from app.domain.errors import InvalidInputError


class AnalyticsGranularity(str, enum.Enum):
    """Values double as PostgreSQL date_trunc() fields."""
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


# None: no limit. Periods requested without granularity (the dashboard) use DEFAULT_MAX_SPAN.
_MAX_SPAN_BY_GRANULARITY: dict[AnalyticsGranularity, timedelta | None] = {
    AnalyticsGranularity.DAY: timedelta(days=730),
    AnalyticsGranularity.WEEK: timedelta(days=365 * 5),
    AnalyticsGranularity.MONTH: timedelta(days=365 * 10),
    AnalyticsGranularity.YEAR: None,
}
DEFAULT_MAX_SPAN = timedelta(days=730)


def ensure_valid_period(start: date, end: date, granularity: AnalyticsGranularity | None = None) -> None:
    if start > end:
        raise InvalidInputError("Analytics start date must be before or equal to end date")

    max_span = _MAX_SPAN_BY_GRANULARITY[granularity] if granularity else DEFAULT_MAX_SPAN
    if max_span is not None and (end - start) > max_span:
        label = f"granularity '{granularity.value}'" if granularity else "this view"
        raise InvalidInputError(f"Requested period exceeds the maximum allowed span for {label}")


def previous_period(
        start: date,
        end: date,
        granularity: AnalyticsGranularity | None = None,
) -> tuple[date, date]:
    """
    Period the requested one is compared with. Expects a period already checked
    by ensure_valid_period.

    Month and year granularities compare with the previous calendar month/year;
    otherwise, with the period of the same length ending the day before `start`.
    """
    if granularity == AnalyticsGranularity.MONTH:
        previous_end = start - timedelta(days=1)
        return previous_end.replace(day=1), previous_end

    if granularity == AnalyticsGranularity.YEAR:
        return date(start.year - 1, 1, 1), date(start.year - 1, 12, 31)

    previous_end = start - timedelta(days=1)
    return previous_end - (end - start), previous_end


@dataclass(frozen=True)
class ComparedPeriods:
    """
    A requested period and the one it is compared with, which always ends
    before it starts -- not always the day before: a year granularity started
    mid-year compares with the whole previous calendar year.
    """
    current_start: date
    current_end: date
    previous_start: date
    previous_end: date


def compared_periods(start: date, end: date, granularity: AnalyticsGranularity | None = None) -> ComparedPeriods:
    """The period and its previous_period(). Expects a period already checked by ensure_valid_period."""
    previous_start, previous_end = previous_period(start, end, granularity)
    return ComparedPeriods(current_start=start, current_end=end, previous_start=previous_start, previous_end=previous_end)


def bucket_start(day: date, granularity: AnalyticsGranularity) -> date:
    """Same truncation as PostgreSQL's date_trunc(): weeks start on Monday."""
    match granularity:
        case AnalyticsGranularity.DAY:
            return day
        case AnalyticsGranularity.WEEK:
            return day - timedelta(days=day.weekday())
        case AnalyticsGranularity.MONTH:
            return day.replace(day=1)
        case AnalyticsGranularity.YEAR:
            return day.replace(month=1, day=1)


def _next_bucket(bucket: date, granularity: AnalyticsGranularity) -> date:
    match granularity:
        case AnalyticsGranularity.DAY:
            return bucket + timedelta(days=1)
        case AnalyticsGranularity.WEEK:
            return bucket + timedelta(days=7)
        case AnalyticsGranularity.MONTH:
            return date(bucket.year + bucket.month // 12, bucket.month % 12 + 1, 1)
        case AnalyticsGranularity.YEAR:
            return date(bucket.year + 1, 1, 1)


def period_buckets(start: date, end: date, granularity: AnalyticsGranularity) -> list[date]:
    """Every bucket overlapping [start, end], in order. The first one may start before `start`."""
    buckets: list[date] = []
    current = bucket_start(start, granularity)

    while current <= end:
        buckets.append(current)
        current = _next_bucket(current, granularity)

    return buckets


def fill_series(
        amounts_by_bucket: Mapping[date, Decimal],
        start: date,
        end: date,
        granularity: AnalyticsGranularity,
) -> list[tuple[date, Decimal]]:
    """One (bucket, amount) pair per bucket of the period; buckets without transaction are zero."""
    return [
        (bucket, amounts_by_bucket.get(bucket, Decimal("0")))
        for bucket in period_buckets(start, end, granularity)
    ]
