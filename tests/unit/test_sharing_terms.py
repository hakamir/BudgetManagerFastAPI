from datetime import date
from decimal import Decimal

import pytest

from app.domain.errors import InvalidInputError, ConflictError
from app.domain.sharing import decide_terms, build_terms_shares, ShareInput, ensure_valid_period_length, \
    ensure_can_vote_on_terms, pick_upcoming_terms, ensure_payers_have_share
from app.models import SharingTermsStatus, SharingSplitMode, SharingTerms, SharingTermsShare, \
    SharingMemberStatus, SharingPeriodUnit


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
    assert [(s.member_id, s.weight) for s in shares] == [(1, None), (2, None)]


@pytest.mark.parametrize("mode, requested", [
    (SharingSplitMode.EQUAL, [ShareInput(1)]),  # equal takes no shares
    (SharingSplitMode.MANUAL, [ShareInput(1, weight=Decimal("100"))]),  # member 2 missing
    (SharingSplitMode.MANUAL, [ShareInput(1, weight=Decimal("60")), ShareInput(1, weight=Decimal("40"))]),  # duplicate
    (SharingSplitMode.MANUAL, [ShareInput(1, weight=Decimal("60")), ShareInput(2, weight=Decimal("30"))]),  # sum != 100
    (SharingSplitMode.INCOME_PRORATA, [ShareInput(1), ShareInput(2)]),  # prorata takes no shares
])
def test_invalid_shares_are_refused(mode, requested):
    with pytest.raises(InvalidInputError):
        build_terms_shares(mode, requested, [1, 2])


def test_valid_manual_and_prorata_shares():
    manual = build_terms_shares(
        SharingSplitMode.MANUAL, [ShareInput(2, weight=Decimal("40")), ShareInput(1, weight=Decimal("60"))], [1, 2])
    assert [(s.member_id, s.weight) for s in manual] == [(1, Decimal("60")), (2, Decimal("40"))]

    prorata = build_terms_shares(SharingSplitMode.INCOME_PRORATA, [], [2, 1])
    assert [(s.member_id, s.weight) for s in prorata] == [(1, None), (2, None)]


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
