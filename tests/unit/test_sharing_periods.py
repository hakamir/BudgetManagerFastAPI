from datetime import date

import pytest

import app.domain.sharing as sharing_domain
from app.domain.errors import ConflictError, InvalidInputError
from app.models import SharingPeriod, SharingPeriodStatus, SharingTerms

TODAY = date(2026, 10, 5)


def _period(starts_on, ends_on, *, terms=None, status=SharingPeriodStatus.OPEN):
    return SharingPeriod(starts_on=starts_on, ends_on=ends_on, terms=terms, status=status)


def _terms():
    return SharingTerms()


@pytest.mark.parametrize("starts_on, ends_on", [
    (date(2026, 12, 1), date(2026, 12, 31)),
    (date(2027, 2, 1), date(2027, 2, 28)),
    (date(2028, 2, 1), date(2028, 2, 29)),  # leap year
])
def test_a_period_is_a_calendar_month(starts_on, ends_on):
    bounds = sharing_domain.build_period_bounds(starts_on)

    assert (bounds.starts_on, bounds.ends_on) == (starts_on, ends_on)


def test_missing_periods_cover_today():
    missing = sharing_domain.build_missing_periods([date(2026, 8, 1)], TODAY)

    assert [(b.starts_on, b.ends_on) for b in missing] == [
        (date(2026, 9, 1), date(2026, 9, 30)),
        (date(2026, 10, 1), date(2026, 10, 31)),
    ]


def test_no_missing_period_when_today_is_covered():
    assert sharing_domain.build_missing_periods([date(2026, 9, 1), date(2026, 10, 1)], TODAY) == []


def test_a_deleted_month_is_missing_once_it_has_come():
    starts = [date(2026, 8, 1), date(2026, 9, 1), date(2026, 11, 1)]  # October was deleted while in the future

    assert [b.starts_on for b in sharing_domain.build_missing_periods(starts, TODAY)] == [date(2026, 10, 1)]
    assert sharing_domain.build_missing_periods(starts, date(2026, 9, 30)) == []


def test_future_periods_are_contiguous():
    periods = sharing_domain.build_future_periods(date(2026, 10, 31), 3)

    assert [b.starts_on for b in periods] == [date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1)]
    assert periods[-1].ends_on == date(2027, 1, 31)


def test_future_periods_follow_the_length_of_february():
    periods = sharing_domain.build_future_periods(date(2028, 1, 31), 2)

    assert [(b.starts_on, b.ends_on) for b in periods] == [
        (date(2028, 2, 1), date(2028, 2, 29)),
        (date(2028, 3, 1), date(2028, 3, 31)),
    ]


@pytest.mark.parametrize("how_many", [0, sharing_domain.MAX_PERIODS_PER_BATCH + 1])
def test_a_batch_has_a_bounded_size(how_many):
    with pytest.raises(InvalidInputError):
        sharing_domain.build_future_periods(date(2026, 10, 31), how_many)


def test_booking_period_picks_the_containing_one():
    september, october = _period(date(2026, 9, 1), date(2026, 9, 30)), _period(date(2026, 10, 1), date(2026, 10, 31))

    assert sharing_domain.pick_booking_period([october, september], date(2026, 9, 10)) is september


def test_booking_period_of_a_forgotten_expense_is_the_oldest_open_one():
    september = _period(date(2026, 9, 1), date(2026, 9, 30))

    assert sharing_domain.pick_booking_period([september], date(2026, 7, 1)) is september


def test_booking_period_is_none_past_the_last_period():
    october = _period(date(2026, 10, 1), date(2026, 10, 31))

    assert sharing_domain.pick_booking_period([october], date(2027, 1, 1)) is None


def test_booking_period_can_be_a_future_period():
    future = _period(date(2026, 11, 1), date(2026, 11, 30))

    assert sharing_domain.pick_booking_period([_period(date(2026, 10, 1), date(2026, 10, 31)), future],
                                              date(2026, 11, 15)) is future


def test_booking_period_without_any_open_period_is_a_conflict():
    with pytest.raises(ConflictError):
        sharing_domain.pick_booking_period([], TODAY)


def test_only_a_period_that_has_not_started_can_be_deleted():
    started = _period(date(2026, 10, 1), date(2026, 10, 31))
    future = _period(date(2026, 11, 1), date(2026, 11, 30))

    with pytest.raises(ConflictError):
        sharing_domain.ensure_period_deletable(started, TODAY)
    sharing_domain.ensure_period_deletable(future, TODAY)


def test_the_period_covering_a_day_is_found_whatever_its_status():
    september = _period(date(2026, 9, 1), date(2026, 9, 30), status=SharingPeriodStatus.CLOSED)
    october = _period(date(2026, 10, 1), date(2026, 10, 31))

    assert sharing_domain.pick_period_covering([september, october], date(2026, 9, 30)) is september
    assert sharing_domain.pick_period_covering([september, october], date(2026, 10, 1)) is october
    assert sharing_domain.pick_period_covering([september, october], date(2026, 11, 1)) is None
