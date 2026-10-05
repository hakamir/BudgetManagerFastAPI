from decimal import Decimal

import pytest

from app.domain.errors import InvalidInputError
from app.domain.sharing import (
    ShareInput, allocate_total, build_balance_lines, build_split_weights, build_terms_shares,
    build_excluded_member_ids, resolve_zero_income_policy, is_prorata_unavailable
)
from app.models import SharingSplitMode, SharingTermsShare, SharingZeroIncomePolicy

D = Decimal
PRORATA = SharingSplitMode.INCOME_PRORATA


def _shares(*member_ids: int) -> list[SharingTermsShare]:
    return [SharingTermsShare(member_id=member_id) for member_id in member_ids]


@pytest.mark.parametrize("mode", [SharingSplitMode.EQUAL, PRORATA])
def test_equal_and_prorata_take_no_client_shares(mode):
    assert [(share.member_id, share.weight) for share in build_terms_shares(mode, [], [2, 1])] == [(1, None), (2, None)]
    with pytest.raises(InvalidInputError):
        build_terms_shares(mode, [ShareInput(1, weight=D("50"))], [1, 2])


def test_prorata_weighs_the_incomes_of_the_period():
    assert build_split_weights(PRORATA, _shares(1, 2), {1: D("3000"), 2: D("1000")}) == {1: D("75"), 2: D("25")}


def test_an_income_of_a_member_without_share_is_ignored():
    assert build_split_weights(PRORATA, _shares(1, 2), {1: D("1000"), 3: D("9000")}) == {1: D("100"), 2: D("0")}


def test_prorata_without_any_income_is_allowed_and_splits_equally():
    assert build_split_weights(PRORATA, _shares(1, 2), {}) == {1: D("50"), 2: D("50")}


def test_member_without_income_owes_nothing_and_is_fully_reimbursed():
    weights = build_split_weights(PRORATA, _shares(1, 2), {1: D("2000")})

    assert allocate_total(D("30.00"), weights) == {1: D("30.00"), 2: D("0.00")}
    lines = build_balance_lines(paid_by_member={2: D("30.00")}, weights=weights, carried_in={})
    assert lines[1].net_amount == D("-30.00")
    assert lines[2].net_amount == D("30.00")


def test_zero_income_policy_defaults_to_reimburse():
    assert resolve_zero_income_policy(PRORATA, None) is SharingZeroIncomePolicy.REIMBURSE
    assert resolve_zero_income_policy(SharingSplitMode.EQUAL, None) is SharingZeroIncomePolicy.REIMBURSE


@pytest.mark.parametrize("mode", [SharingSplitMode.EQUAL, SharingSplitMode.MANUAL])
def test_zero_income_policy_is_rejected_outside_prorata(mode):
    with pytest.raises(InvalidInputError):
        resolve_zero_income_policy(mode, SharingZeroIncomePolicy.EXCLUDE)


def test_reimburse_counts_the_payments_of_a_member_without_income():
    shares, incomes = _shares(1, 2), {1: D("2000")}
    weights = build_split_weights(PRORATA, shares, incomes)
    excluded = build_excluded_member_ids(PRORATA, SharingZeroIncomePolicy.REIMBURSE, shares, incomes)

    lines = build_balance_lines({1: D("10.00"), 2: D("30.00")}, weights, {}, excluded=excluded)

    assert lines[1].due_amount == D("40.00") and lines[1].net_amount == D("-30.00")
    assert lines[2].due_amount == D("0.00") and lines[2].net_amount == D("30.00")


def test_exclude_leaves_the_payments_of_a_member_without_income_out():
    shares, incomes = _shares(1, 2), {1: D("2000")}
    weights = build_split_weights(PRORATA, shares, incomes)
    excluded = build_excluded_member_ids(PRORATA, SharingZeroIncomePolicy.EXCLUDE, shares, incomes)

    lines = build_balance_lines({1: D("10.00"), 2: D("30.00")}, weights, {}, excluded=excluded)

    assert excluded == {2}
    assert lines[1].due_amount == D("10.00") and lines[1].net_amount == D("0.00")
    assert lines[2].paid_amount == D("0") and lines[2].net_amount == D("0.00")


def test_exclude_excludes_nobody_when_nobody_has_income():
    assert build_excluded_member_ids(PRORATA, SharingZeroIncomePolicy.EXCLUDE, _shares(1, 2), {}) == set()


def test_exclude_only_applies_to_prorata():
    shares = [SharingTermsShare(member_id=1, weight=D("100")), SharingTermsShare(member_id=2, weight=D("0"))]
    assert build_excluded_member_ids(SharingSplitMode.MANUAL, SharingZeroIncomePolicy.EXCLUDE, shares, {}) == set()


def test_prorata_is_unavailable_without_any_income():
    shares = _shares(1, 2)

    assert is_prorata_unavailable(PRORATA, shares, {})
    assert is_prorata_unavailable(PRORATA, shares, {1: D("0")})
    assert not is_prorata_unavailable(PRORATA, shares, {1: D("2000")})
    assert not is_prorata_unavailable(SharingSplitMode.EQUAL, [], {})
