from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.domain.errors import InvalidInputError
from app.domain.periods import (
    AnalyticsGranularity as G,
    bucket_start,
    ensure_valid_period,
    fill_series,
    period_buckets,
    previous_period,
)


# ---------------------------------------------------------------------------
# ensure_valid_period
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "end", "granularity"),
    [
        (date(2026, 1, 1), date(2026, 1, 1), None),  # a single day
        (date(2026, 1, 1), date(2027, 12, 31), G.DAY),
        (date(2000, 1, 1), date(2099, 12, 31), G.YEAR),  # no limit
    ],
)
def test_valid_periods(start, end, granularity):
    ensure_valid_period(start, end, granularity)


@pytest.mark.parametrize(
    ("start", "end", "granularity"),
    [
        (date(2026, 1, 2), date(2026, 1, 1), None),  # inverted
        (date(2026, 1, 1), date(2026, 1, 1) + timedelta(days=731), None),  # dashboard default span
        (date(2026, 1, 1), date(2026, 1, 1) + timedelta(days=731), G.DAY),
        (date(2026, 1, 1), date(2026, 1, 1) + timedelta(days=365 * 5 + 1), G.WEEK),
        (date(2026, 1, 1), date(2026, 1, 1) + timedelta(days=365 * 10 + 1), G.MONTH),
    ],
)
def test_invalid_periods(start, end, granularity):
    with pytest.raises(InvalidInputError):
        ensure_valid_period(start, end, granularity)


# ---------------------------------------------------------------------------
# previous_period
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("start", "end", "granularity", "expected"),
    [
        # Same length, ending the day before.
        (date(2026, 1, 1), date(2026, 1, 31), None, (date(2025, 12, 1), date(2025, 12, 31))),
        (date(2026, 3, 1), date(2026, 3, 31), G.DAY, (date(2026, 1, 29), date(2026, 2, 28))),
        # Calendar month / year.
        (date(2026, 3, 1), date(2026, 3, 31), G.MONTH, (date(2026, 2, 1), date(2026, 2, 28))),
        (date(2026, 1, 1), date(2026, 12, 31), G.YEAR, (date(2025, 1, 1), date(2025, 12, 31))),
    ],
)
def test_previous_period(start, end, granularity, expected):
    assert previous_period(start, end, granularity) == expected


# ---------------------------------------------------------------------------
# Buckets and series
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("granularity", "expected"),
    [
        (G.DAY, date(2026, 1, 15)),
        (G.WEEK, date(2026, 1, 12)),  # Thursday -> Monday, as date_trunc('week')
        (G.MONTH, date(2026, 1, 1)),
        (G.YEAR, date(2026, 1, 1)),
    ],
)
def test_bucket_start(granularity, expected):
    assert bucket_start(date(2026, 1, 15), granularity) == expected


def test_weekly_buckets_start_on_the_monday_before_the_period():
    assert period_buckets(date(2026, 1, 1), date(2026, 1, 20), G.WEEK) == [
        date(2025, 12, 29), date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19),
    ]


def test_monthly_buckets_cross_the_year():
    assert period_buckets(date(2025, 11, 15), date(2026, 2, 1), G.MONTH) == [
        date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1),
    ]


def test_yearly_buckets():
    assert period_buckets(date(2024, 6, 1), date(2026, 1, 1), G.YEAR) == [
        date(2024, 1, 1), date(2025, 1, 1), date(2026, 1, 1),
    ]


def test_fill_series_sets_missing_buckets_to_zero():
    series = fill_series({date(2026, 1, 2): Decimal("40")}, date(2026, 1, 1), date(2026, 1, 3), G.DAY)

    assert series == [
        (date(2026, 1, 1), Decimal("0")),
        (date(2026, 1, 2), Decimal("40")),
        (date(2026, 1, 3), Decimal("0")),
    ]
