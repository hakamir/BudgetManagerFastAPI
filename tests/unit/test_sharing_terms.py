from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from app.domain.errors import InvalidInputError, ConflictError
from app.domain.sharing import decide_terms, build_terms_shares, ShareInput, resolve_terms_effective_from, \
    ensure_valid_period_length, is_terms_stale, cancel_stale_pending_terms, ensure_can_vote_on_terms, \
    pick_upcoming_terms, rebase_open_period, ensure_payers_have_share
from app.models import SharingTermsStatus, SharingSplitMode, SharingTerms, SharingTermsShare, \
    SharingMemberStatus, SharingPeriod, SharingPeriodStatus, SharingPeriodUnit


@pytest.mark.parametrize("approvals, expected", [
    ({1: True, 2: True}, SharingTermsStatus.ACCEPTED),
    ({1: True}, SharingTermsStatus.PENDING),
    ({1: True, 2: False}, SharingTermsStatus.REJECTED),
    ({1: True, 2: True, 3: False}, SharingTermsStatus.ACCEPTED),  # member 3 has left
])
def test_decide_terms(approvals, expected):
    assert decide_terms(approvals, [1, 2]) == expected


def test_equal_split_creates_a_share_per_active_member():
    shares = build_terms_shares(SharingSplitMode.EQUAL, [], [2, 1])
    assert [(s.member_id, s.declared_income, s.weight) for s in shares] == [(1, None, None), (2, None, None)]


@pytest.mark.parametrize("mode, requested", [
    (SharingSplitMode.EQUAL, [ShareInput(1)]),  # equal takes no shares
    (SharingSplitMode.MANUAL, [ShareInput(1, weight=Decimal("100"))]),  # member 2 missing
    (SharingSplitMode.MANUAL, [ShareInput(1, weight=Decimal("60")), ShareInput(1, weight=Decimal("40"))]),  # duplicate
    (SharingSplitMode.MANUAL, [ShareInput(1, weight=Decimal("60")), ShareInput(2, weight=Decimal("30"))]),  # sum != 100
    (SharingSplitMode.MANUAL, [ShareInput(1, Decimal("5"), Decimal("50")), ShareInput(2, weight=Decimal("50"))]),
    (SharingSplitMode.INCOME_PRORATA, [ShareInput(1, Decimal("10")), ShareInput(2)]),
])
def test_invalid_shares_are_refused(mode, requested):
    with pytest.raises(InvalidInputError):
        build_terms_shares(mode, requested, [1, 2])


def test_income_prorata_without_any_income_is_allowed():
    shares = build_terms_shares(
        SharingSplitMode.INCOME_PRORATA, [ShareInput(1, Decimal("0")), ShareInput(2, Decimal("0"))], [1, 2]
    )
    assert [share.declared_income for share in shares] == [Decimal("0"), Decimal("0")]


def test_valid_manual_and_prorata_shares():
    manual = build_terms_shares(
        SharingSplitMode.MANUAL, [ShareInput(2, weight=Decimal("40")), ShareInput(1, weight=Decimal("60"))], [1, 2])
    assert [(s.member_id, s.weight) for s in manual] == [(1, Decimal("60")), (2, Decimal("40"))]

    prorata = build_terms_shares(
        SharingSplitMode.INCOME_PRORATA, [ShareInput(1, Decimal("3000")), ShareInput(2, Decimal("0"))], [1, 2])
    assert [s.declared_income for s in prorata] == [Decimal("3000"), Decimal("0")]


def make_period(starts_on=date(2026, 9, 1), ends_on=date(2026, 9, 30), status=SharingPeriodStatus.OPEN):
    return SharingPeriod(starts_on=starts_on, ends_on=ends_on, status=status)


def test_terms_effective_from():
    open_period = make_period()
    assert resolve_terms_effective_from(False, open_period) == date(2026, 10, 1)
    assert resolve_terms_effective_from(True, open_period) == date(2026, 9, 1)
    with pytest.raises(ConflictError):
        resolve_terms_effective_from(True, make_period(status=SharingPeriodStatus.CLOSED))



@pytest.mark.parametrize("unit, count, valid", [
    (SharingPeriodUnit.MONTH, 12, True), (SharingPeriodUnit.MONTH, 13, False),
    (SharingPeriodUnit.WEEK, 52, True), (SharingPeriodUnit.WEEK, 53, False),
    (SharingPeriodUnit.DAY, 365, True), (SharingPeriodUnit.DAY, 366, False),
])
def test_period_length_limits(unit, count, valid):
    if valid:
        ensure_valid_period_length(unit, count)
    else:
        with pytest.raises(InvalidInputError):
            ensure_valid_period_length(unit, count)


def make_terms(status=SharingTermsStatus.PENDING, effective_from=date(2026, 10, 1), members=(1, 2)) -> SharingTerms:
    return SharingTerms(
        status=status, effective_from=effective_from,
        shares=[SharingTermsShare(member_id=member_id) for member_id in members],
    )


def test_terms_are_stale_when_the_period_or_the_members_changed():
    latest = make_period()
    terms = make_terms()  # starts 2026-10-01: the next period
    assert not is_terms_stale(terms, latest, [1, 2], [])
    assert is_terms_stale(terms, make_period(date(2026, 11, 1), date(2026, 11, 30)), [1, 2], [])
    assert is_terms_stale(terms, latest, [1, 2, 3], [])  # a member joined
    assert is_terms_stale(terms, latest, [1], [])        # a member left


def test_immediate_terms_need_an_open_period_and_covered_payers():
    immediate = make_terms(effective_from=date(2026, 9, 1))
    assert not is_terms_stale(immediate, make_period(), [1, 2], [1])
    assert is_terms_stale(immediate, make_period(status=SharingPeriodStatus.CLOSED), [1, 2], [])
    assert is_terms_stale(immediate, make_period(), [1, 2], [3])  # a former member paid




def test_cancel_stale_pending_terms_only_touches_stale_pending_ones():
    stale = make_terms()
    accepted = make_terms(SharingTermsStatus.ACCEPTED)
    now = datetime(2026, 9, 15, tzinfo=timezone.utc)

    cancel_stale_pending_terms([stale, accepted], make_period(), [1, 2, 3], [], now)

    assert stale.status is SharingTermsStatus.CANCELLED and stale.decided_at == now
    assert accepted.status is SharingTermsStatus.ACCEPTED


@pytest.mark.parametrize("actor, terms_status, has_voted, archived", [
    (SharingMemberStatus.INVITED, SharingTermsStatus.PENDING, False, False),
    (SharingMemberStatus.ACTIVE, SharingTermsStatus.ACCEPTED, False, False),
    (SharingMemberStatus.ACTIVE, SharingTermsStatus.PENDING, True, False),
    (SharingMemberStatus.ACTIVE, SharingTermsStatus.PENDING, False, True),
])
def test_ensure_can_vote_refuses(actor, terms_status, has_voted, archived):
    with pytest.raises(ConflictError):
        ensure_can_vote_on_terms(actor, terms_status, has_voted=has_voted, archived=archived)


def test_ensure_can_vote_accepts_an_active_member_on_pending_terms():
    ensure_can_vote_on_terms(SharingMemberStatus.ACTIVE, SharingTermsStatus.PENDING, has_voted=False, archived=False)


def test_pick_upcoming_terms():
    past = make_terms(SharingTermsStatus.ACCEPTED, date(2026, 9, 1))
    future = make_terms(SharingTermsStatus.ACCEPTED, date(2026, 10, 1))
    pending = make_terms(SharingTermsStatus.PENDING, date(2026, 10, 1))

    assert pick_upcoming_terms([past, future, pending], date(2026, 9, 15)) is future
    assert pick_upcoming_terms([past], date(2026, 9, 15)) is None


def test_ensure_payers_have_share():
    ensure_payers_have_share([1], [1, 2])
    with pytest.raises(ConflictError):
        ensure_payers_have_share([3], [1, 2])


def test_rebase_open_period_only_for_terms_starting_with_it():
    period = make_period()
    later, immediate = make_terms(), make_terms(effective_from=date(2026, 9, 1))

    rebase_open_period(period, later)
    assert period.terms is None
    rebase_open_period(make_period(status=SharingPeriodStatus.CLOSED), immediate)  # closed: untouched
    rebase_open_period(period, immediate)
    assert period.terms is immediate
