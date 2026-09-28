"""Scheduling rules of recurring transactions: when the next occurrences fall."""
import calendar
from datetime import date

from dateutil.relativedelta import relativedelta

from app.domain.errors import InvalidInputError
from app.models.recurring import RecurrenceUnit


def next_occurrence(
        current: date,
        unit: RecurrenceUnit,
        interval: int,
        anchor_day: int,
        anchor_to_month_end: bool,
) -> date:
    """
    Occurrence following `current`.

    `anchor_day` is the day of month of the first occurrence: a monthly rule
    started on the 31st falls back to the 28th in February, then returns to the
    31st in March instead of drifting.
    """
    if unit == RecurrenceUnit.DAY:
        return current + relativedelta(days=interval)
    if unit == RecurrenceUnit.WEEK:
        return current + relativedelta(weeks=interval)

    months = interval if unit == RecurrenceUnit.MONTH else interval * 12
    target = current + relativedelta(months=months)
    last_day_of_target_month = calendar.monthrange(target.year, target.month)[1]

    if anchor_to_month_end or anchor_day > last_day_of_target_month:
        day = last_day_of_target_month
    else:
        day = anchor_day
    return target.replace(day=day)


def due_occurrences(
        start: date,
        unit: RecurrenceUnit,
        interval: int,
        anchor_to_month_end: bool,
        today: date,
        max_occurrences: int | None = None,
        end_date: date | None = None,
) -> tuple[list[date], date]:
    """
    Returns (occurrences due today or earlier, first occurrence strictly in the future).

    Stops early at end_date or max_occurrences: a backfill never generates
    occurrences the rule itself would not have produced.
    """
    anchor_day = start.day
    occurrences: list[date] = []
    current = start

    while current <= today:
        if end_date is not None and current > end_date:
            break
        if max_occurrences is not None and len(occurrences) >= max_occurrences:
            break
        occurrences.append(current)
        current = next_occurrence(current, unit, interval, anchor_day, anchor_to_month_end)

    return occurrences, current


def ensure_end_date_not_before_start(start: date, end_date: date | None) -> None:
    """
    The start is the first revision's effective date, which lives in another
    table: the rule cannot be a CHECK constraint, and must hold after any
    mutation (structural update, revision correction or deletion).
    """
    if end_date is not None and end_date < start:
        raise InvalidInputError(f"end_date ({end_date}) must be on or after the start date ({start})")
