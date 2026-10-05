from datetime import date

import pytest

import app.domain.sharing as sharing_domain
from app.domain.errors import ConflictError, InvalidInputError
from app.models import SharingPeriod, SharingPeriodStatus, SharingPeriodUnit, SharingTerms

MONTH = SharingPeriodUnit.MONTH
TODAY = date(2026, 10, 5)


def _period(starts_on, ends_on, *, merged_count=1, terms=None, status=SharingPeriodStatus.OPEN):
    return SharingPeriod(starts_on=starts_on, ends_on=ends_on, merged_count=merged_count, terms=terms, status=status)


def _terms():
    return SharingTerms()


def test_missing_periods_cover_today():
    missing = sharing_domain.build_missing_periods(date(2026, 8, 31), MONTH, 1, TODAY)

    assert [(b.starts_on, b.ends_on) for b in missing] == [
        (date(2026, 9, 1), date(2026, 9, 30)),
        (date(2026, 10, 1), date(2026, 10, 31)),
    ]


def test_no_missing_period_when_today_is_covered():
    assert sharing_domain.build_missing_periods(date(2026, 10, 31), MONTH, 1, TODAY) == []


def test_missing_periods_follow_a_weekly_cadence():
    missing = sharing_domain.build_missing_periods(date(2026, 10, 4), SharingPeriodUnit.WEEK, 2, date(2026, 10, 30))

    assert [(b.starts_on, b.ends_on) for b in missing] == [
        (date(2026, 10, 5), date(2026, 10, 18)),
        (date(2026, 10, 19), date(2026, 11, 1)),
    ]


def test_future_periods_are_contiguous():
    periods = sharing_domain.build_future_periods(date(2026, 10, 31), MONTH, 1, 3)

    assert [b.starts_on for b in periods] == [date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1)]
    assert periods[-1].ends_on == date(2027, 1, 31)


@pytest.mark.parametrize("how_many", [0, sharing_domain.MAX_PERIODS_PER_BATCH + 1])
def test_a_batch_has_a_bounded_size(how_many):
    with pytest.raises(InvalidInputError):
        sharing_domain.build_future_periods(date(2026, 10, 31), MONTH, 1, how_many)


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


def test_merge_takes_the_range_the_count_and_the_latest_rules():
    old_terms, new_terms = _terms(), _terms()
    august = _period(date(2026, 8, 1), date(2026, 8, 31), merged_count=2, terms=old_terms)
    september = _period(date(2026, 9, 1), date(2026, 9, 30), terms=new_terms)
    october = _period(date(2026, 10, 1), date(2026, 10, 31))

    merge = sharing_domain.plan_period_merge([october, september, august], TODAY)

    assert merge.survivor is august
    assert merge.absorbed == (september,)
    assert merge.ends_on == date(2026, 9, 30)
    assert merge.merged_count == 3
    assert merge.terms is new_terms


def test_no_merge_with_a_single_past_period():
    september, october = _period(date(2026, 9, 1), date(2026, 9, 30)), _period(date(2026, 10, 1), date(2026, 10, 31))

    assert sharing_domain.plan_period_merge([september, october], TODAY) is None


def test_closed_periods_do_not_merge():
    closed = _period(date(2026, 8, 1), date(2026, 8, 31), status=SharingPeriodStatus.CLOSED)
    september = _period(date(2026, 9, 1), date(2026, 9, 30))

    assert sharing_domain.plan_period_merge([closed, september], TODAY) is None


def test_merge_is_announced_the_day_after_the_current_period_ends():
    september, october = _period(date(2026, 9, 1), date(2026, 9, 30)), _period(date(2026, 10, 1), date(2026, 10, 31))

    assert sharing_domain.build_merge_planned_on([september, october], TODAY) == date(2026, 11, 1)
    assert sharing_domain.build_merge_planned_on([october], TODAY) is None


def test_only_a_period_that_has_not_started_can_be_deleted():
    started = _period(date(2026, 10, 1), date(2026, 10, 31))
    future = _period(date(2026, 11, 1), date(2026, 11, 30))

    with pytest.raises(ConflictError):
        sharing_domain.ensure_period_deletable(started, TODAY)
    sharing_domain.ensure_period_deletable(future, TODAY)


def test_accepted_rules_rebase_the_future_periods_only():
    old, new = _terms(), _terms()
    current = _period(date(2026, 10, 1), date(2026, 10, 31), terms=old)
    future = _period(date(2026, 11, 1), date(2026, 11, 30), terms=old)

    sharing_domain.rebase_future_periods([current, future], new, TODAY)

    assert current.terms is old
    assert future.terms is new


def test_later_accepted_rules_drop_the_upcoming_ones():
    from app.models import SharingTermsStatus

    accepted = SharingTerms(status=SharingTermsStatus.PENDING, effective_from=date(2026, 10, 1))
    upcoming = SharingTerms(status=SharingTermsStatus.ACCEPTED, effective_from=date(2026, 11, 1))
    in_force = SharingTerms(status=SharingTermsStatus.ACCEPTED, effective_from=date(2026, 9, 1))

    sharing_domain.supersede_upcoming_terms([accepted, upcoming, in_force], accepted, TODAY)

    assert upcoming.status is SharingTermsStatus.CANCELLED
    assert in_force.status is SharingTermsStatus.ACCEPTED
