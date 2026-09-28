from datetime import date

import pytest

from app.models.recurring import RecurrenceUnit
from app.repositories.recurring.queries import compute_due_occurrences
from app.repositories.recurring.utils import compute_next_run


@pytest.mark.parametrize(
    ("current", "unit", "interval", "anchor_day", "month_end", "expected"),
    [
        (date(2026, 1, 15), RecurrenceUnit.DAY, 3, 15, False, date(2026, 1, 18)),
        (date(2026, 1, 15), RecurrenceUnit.WEEK, 2, 15, False, date(2026, 1, 29)),
        (date(2026, 1, 31), RecurrenceUnit.MONTH, 1, 31, False, date(2026, 2, 28)),
        (date(2026, 2, 28), RecurrenceUnit.MONTH, 1, 31, False, date(2026, 3, 31)),
        (date(2026, 1, 15), RecurrenceUnit.MONTH, 1, 15, True, date(2026, 2, 28)),
        (date(2024, 2, 29), RecurrenceUnit.YEAR, 1, 29, False, date(2025, 2, 28)),
        (date(2026, 1, 10), RecurrenceUnit.MONTH, 12, 10, False, date(2027, 1, 10)),
    ],
)
def test_compute_next_run(current, unit, interval, anchor_day, month_end, expected):
    assert compute_next_run(current, unit, interval, anchor_day, month_end) == expected


def test_due_occurrences_start_in_future():
    start = date(2026, 6, 1)
    assert compute_due_occurrences(start, RecurrenceUnit.MONTH, 1, False, today=date(2026, 5, 1)) == ([], start)


def test_due_occurrences_include_today_and_keep_anchor_day():
    occurrences, next_run = compute_due_occurrences(
        date(2026, 1, 31), RecurrenceUnit.MONTH, 1, False, today=date(2026, 4, 30),
    )
    assert occurrences == [date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)]
    assert next_run == date(2026, 5, 31)


def test_due_occurrences_stop_at_max_occurrences():
    occurrences, next_run = compute_due_occurrences(
        date(2026, 1, 1), RecurrenceUnit.MONTH, 1, False, today=date(2026, 12, 31), max_occurrences=2,
    )
    assert occurrences == [date(2026, 1, 1), date(2026, 2, 1)]
    assert next_run == date(2026, 3, 1)


def test_due_occurrences_stop_at_end_date():
    occurrences, next_run = compute_due_occurrences(
        date(2026, 1, 1), RecurrenceUnit.MONTH, 1, False, today=date(2026, 12, 31), end_date=date(2026, 2, 15),
    )
    assert occurrences == [date(2026, 1, 1), date(2026, 2, 1)]
    assert next_run == date(2026, 3, 1)
