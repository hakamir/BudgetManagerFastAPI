from datetime import date
from decimal import Decimal

import pytest

from app.domain.errors import InvalidInputError
from app.domain.sharing import decide_terms, build_terms_shares, ShareInput, resolve_terms_effective_from, \
    ensure_valid_period_length
from app.models import SharingTermsStatus, SharingSplitMode, SharingPeriodUnit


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
    (SharingSplitMode.INCOME_PRORATA, [ShareInput(1, Decimal("0")), ShareInput(2, Decimal("0"))]),
    (SharingSplitMode.INCOME_PRORATA, [ShareInput(1, Decimal("10")), ShareInput(2)]),
])
def test_invalid_shares_are_refused(mode, requested):
    with pytest.raises(InvalidInputError):
        build_terms_shares(mode, requested, [1, 2])


def test_valid_manual_and_prorata_shares():
    manual = build_terms_shares(
        SharingSplitMode.MANUAL, [ShareInput(2, weight=Decimal("40")), ShareInput(1, weight=Decimal("60"))], [1, 2])
    assert [(s.member_id, s.weight) for s in manual] == [(1, Decimal("60")), (2, Decimal("40"))]

    prorata = build_terms_shares(
        SharingSplitMode.INCOME_PRORATA, [ShareInput(1, Decimal("3000")), ShareInput(2, Decimal("0"))], [1, 2])
    assert [s.declared_income for s in prorata] == [Decimal("3000"), Decimal("0")]


def test_effective_from_defaults_to_the_day_after_the_last_period():
    assert resolve_terms_effective_from(None, date(2026, 9, 30)) == date(2026, 10, 1)
    with pytest.raises(InvalidInputError):
        resolve_terms_effective_from(date(2026, 11, 1), date(2026, 9, 30))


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
