from datetime import date, datetime, timezone

import pytest

import app.domain.sharing as sharing_domain
from app.domain.errors import ConflictError
from app.models import SharingPeriod, SharingPeriodStatus, SharingTerms, SharingTermsShare, SharingTermsStatus

TODAY = date(2026, 9, 15)
NOW = datetime(2026, 9, 15, tzinfo=timezone.utc)
ACCEPTED, PENDING, CANCELLED = SharingTermsStatus.ACCEPTED, SharingTermsStatus.PENDING, SharingTermsStatus.CANCELLED


def make_period(period_id, starts_on, ends_on, status=SharingPeriodStatus.OPEN):
    return SharingPeriod(id=period_id, starts_on=starts_on, ends_on=ends_on, status=status)


def make_terms(status, effective_from, *, members=(1, 2), period_only=False, target=None):
    return SharingTerms(
        status=status, effective_from=effective_from, period_only=period_only, target_period_id=target,
        shares=[SharingTermsShare(member_id=member_id) for member_id in members],
    )


@pytest.fixture
def periods():
    """August is past and not closed (a merged period), September is current, October and November are future."""
    return {
        "aug": make_period(1, date(2026, 8, 1), date(2026, 8, 31)),
        "sep": make_period(2, date(2026, 9, 1), date(2026, 9, 30)),
        "oct": make_period(3, date(2026, 10, 1), date(2026, 10, 31)),
        "nov": make_period(4, date(2026, 11, 1), date(2026, 11, 30)),
    }


def test_period_only_terms_never_are_group_terms():
    group_terms = make_terms(ACCEPTED, date(2026, 1, 1))
    retroactive = make_terms(ACCEPTED, date(2026, 8, 1), period_only=True)  # would win on its date alone
    upcoming_only = make_terms(ACCEPTED, date(2026, 10, 1), period_only=True)

    assert sharing_domain.pick_current_terms([group_terms, retroactive], TODAY) is group_terms
    assert sharing_domain.pick_upcoming_terms([group_terms, upcoming_only], TODAY) is None


def test_a_period_follows_the_group_terms_in_force_on_its_start_date():
    t1 = make_terms(ACCEPTED, date(2026, 1, 1))
    t2 = make_terms(ACCEPTED, date(2026, 10, 1))
    t3 = make_terms(ACCEPTED, date(2026, 11, 1))
    pending = make_terms(PENDING, date(2026, 12, 1))

    pick = sharing_domain.pick_current_terms
    assert pick([t1, t2, t3, pending], date(2026, 9, 1)) is t1
    assert pick([t1, t2, t3, pending], date(2026, 10, 1)) is t2
    assert pick([t1, t2, t3, pending], date(2026, 12, 1)) is t3


def test_a_closed_target_is_refused():
    sharing_domain.ensure_terms_target_open(SharingPeriodStatus.OPEN)
    with pytest.raises(ConflictError):
        sharing_domain.ensure_terms_target_open(SharingPeriodStatus.CLOSED)


def test_only_an_ended_period_is_a_past_target(periods):
    assert sharing_domain.is_terms_target_past(periods["aug"], TODAY)
    assert not sharing_domain.is_terms_target_past(periods["sep"], TODAY)  # current
    assert not sharing_domain.is_terms_target_past(periods["oct"], TODAY)  # future
    assert sharing_domain.is_terms_target_past(periods["sep"], date(2026, 10, 1))  # ended yesterday


def test_period_only_rules_govern_the_target_alone(periods):
    open_periods = list(periods.values())
    governed = sharing_domain.pick_governed_periods(open_periods, periods["aug"], period_only=True)
    assert governed == [periods["aug"]]


def test_group_rules_govern_the_target_and_every_later_open_period(periods):
    closed = make_period(5, date(2026, 12, 1), date(2026, 12, 31), SharingPeriodStatus.CLOSED)
    open_periods = [periods["nov"], periods["aug"], closed, periods["oct"], periods["sep"]]

    governed = sharing_domain.pick_governed_periods(open_periods, periods["oct"], period_only=False)
    assert governed == [periods["oct"], periods["nov"]]  # ordered, the closed one is left alone

    assert sharing_domain.pick_governed_periods(open_periods, periods["sep"], period_only=False) == [
        periods["sep"], periods["oct"], periods["nov"]]


def outdated(terms, periods, *, active=(1, 2), payers=None, today=TODAY):
    return sharing_domain.is_terms_outdated(terms, list(periods.values()), active, payers or {}, today)


def test_terms_aimed_at_an_open_period_are_up_to_date(periods):
    assert not outdated(make_terms(PENDING, date(2026, 9, 1), target=2), periods)
    assert not outdated(make_terms(PENDING, date(2026, 8, 1), period_only=True, target=1), periods)


@pytest.mark.parametrize("target", [None, 99])
def test_terms_without_a_found_target_are_outdated(periods, target):
    # NULL: the period was deleted or absorbed by a merge (ON DELETE SET NULL); 99: not an open period anymore
    assert outdated(make_terms(PENDING, date(2026, 9, 1), target=target), periods)


def test_terms_aimed_at_a_closed_period_are_outdated(periods):
    periods["sep"].status = SharingPeriodStatus.CLOSED
    assert outdated(make_terms(PENDING, date(2026, 9, 1), target=2), periods)


def test_a_from_period_proposal_is_outdated_once_its_period_has_ended(periods):
    terms = make_terms(PENDING, date(2026, 9, 1), target=2)
    assert not outdated(terms, periods, today=date(2026, 9, 30))
    assert outdated(terms, periods, today=date(2026, 10, 1))

    # a period-only proposal aims at a past period on purpose
    assert not outdated(make_terms(PENDING, date(2026, 8, 1), period_only=True, target=1), periods,
                        today=date(2026, 10, 1))


def test_terms_are_outdated_when_the_members_changed(periods):
    terms = make_terms(PENDING, date(2026, 9, 1), target=2)
    assert outdated(terms, periods, active=(1, 2, 3))  # a member joined
    assert outdated(terms, periods, active=(1,))  # a member left


def test_payers_of_every_governed_period_need_a_share(periods):
    from_sep = make_terms(PENDING, date(2026, 9, 1), target=2)
    assert outdated(from_sep, periods, payers={3: {3}})  # a former member paid in a later period
    assert not outdated(from_sep, periods, payers={3: {1}})
    assert not outdated(from_sep, periods, payers={1: {3}})  # August is not governed by a rule from September

    august_only = make_terms(PENDING, date(2026, 8, 1), period_only=True, target=1)
    assert outdated(august_only, periods, payers={1: {3}})
    assert not outdated(august_only, periods, payers={2: {3}})  # September is not governed by an August rule


def test_cancel_outdated_pending_terms_only_touches_outdated_pending_ones(periods):
    outdated_terms = make_terms(PENDING, date(2026, 9, 1), target=99)
    accepted = make_terms(ACCEPTED, date(2026, 9, 1), target=99)
    fine = make_terms(PENDING, date(2026, 9, 1), target=2)

    sharing_domain.cancel_outdated_pending_terms(
        [outdated_terms, accepted], periods.values(), [1, 2], {}, TODAY, NOW)
    sharing_domain.cancel_outdated_pending_terms([fine], periods.values(), [1, 2], {}, TODAY, NOW)

    assert outdated_terms.status is CANCELLED and outdated_terms.decided_at == NOW
    assert accepted.status is ACCEPTED
    assert fine.status is PENDING and fine.decided_at is None


def test_rebase_governed_periods(periods):
    new = make_terms(ACCEPTED, date(2026, 10, 1))
    sharing_domain.rebase_governed_periods(periods.values(), periods["oct"], new, period_only=False)
    assert [periods[name].terms for name in ("aug", "sep", "oct", "nov")] == [None, None, new, new]

    only = make_terms(ACCEPTED, date(2026, 8, 1), period_only=True)
    sharing_domain.rebase_governed_periods(periods.values(), periods["aug"], only, period_only=True)
    assert [periods[name].terms for name in ("aug", "sep", "oct", "nov")] == [only, None, new, new]


def test_rules_accepted_later_replace_the_group_rules_starting_with_or_after_them():
    t1 = make_terms(ACCEPTED, date(2026, 1, 1))
    t2 = make_terms(ACCEPTED, date(2026, 9, 1))
    t3 = make_terms(ACCEPTED, date(2026, 11, 1))
    t4 = make_terms(ACCEPTED, date(2026, 10, 1))
    pending = make_terms(PENDING, date(2026, 11, 1))
    period_only = make_terms(ACCEPTED, date(2026, 11, 1), period_only=True)

    sharing_domain.supersede_terms_from([t1, t2, t3, t4, pending, period_only], t4)

    assert [t.status for t in (t1, t2, t3, t4, pending, period_only)] == [
        ACCEPTED, ACCEPTED, CANCELLED, ACCEPTED, PENDING, ACCEPTED]


def test_group_rules_on_the_same_date_replace_each_other():
    old, new = make_terms(ACCEPTED, date(2026, 9, 1)), make_terms(PENDING, date(2026, 9, 1))

    sharing_domain.supersede_terms_from([old, new], new)

    assert old.status is CANCELLED and new.status is PENDING


def test_period_only_rules_replace_those_of_the_same_period_only():
    group_rules = make_terms(ACCEPTED, date(2026, 8, 1))  # same date: another index, both can be accepted
    old = make_terms(ACCEPTED, date(2026, 8, 1), period_only=True)
    other_period = make_terms(ACCEPTED, date(2026, 7, 1), period_only=True)
    new = make_terms(PENDING, date(2026, 8, 1), period_only=True)

    sharing_domain.supersede_terms_from([group_rules, old, other_period, new], new)

    assert [t.status for t in (group_rules, old, other_period, new)] == [ACCEPTED, CANCELLED, ACCEPTED, PENDING]


def test_rebase_following_periods_moves_the_later_open_periods_that_followed_the_previous_rules(periods):
    previous, other, new = (make_terms(ACCEPTED, date(2026, start, 1)) for start in (1, 11, 9))
    december = make_period(5, date(2026, 12, 1), date(2026, 12, 31), SharingPeriodStatus.CLOSED)
    for period in (periods["aug"], periods["sep"], periods["oct"], december):
        period.terms = previous
    periods["nov"].terms = other

    sharing_domain.rebase_following_periods([*periods.values(), december], previous, new, after=date(2026, 9, 1))

    assert periods["aug"].terms is previous  # before
    assert periods["sep"].terms is previous  # the period itself: the caller derives its rules
    assert periods["oct"].terms is new
    assert periods["nov"].terms is other  # follows other rules
    assert december.terms is previous  # closed
