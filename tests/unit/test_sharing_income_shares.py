from decimal import Decimal

import pytest

from app.domain.errors import InvalidInputError
from app.domain.sharing import (
    ShareInput, allocate_total, build_balance_lines, build_requested_shares,
    build_split_weights, build_terms_shares, build_excluded_member_ids, resolve_zero_income_policy,
    is_prorata_unavailable
)
from app.models import SharingSplitMode, SharingTermsShare, SharingZeroIncomePolicy

D = Decimal
PRORATA = SharingSplitMode.INCOME_PRORATA


def test_equal_takes_no_client_shares():
    assert build_requested_shares(SharingSplitMode.EQUAL, [], [1, 2], {}) == []
    with pytest.raises(InvalidInputError):
        build_requested_shares(SharingSplitMode.EQUAL, [ShareInput(1, weight=D("50"))], [1, 2], {})


def test_prorata_rejects_client_shares():
    with pytest.raises(InvalidInputError):
        build_requested_shares(SharingSplitMode.INCOME_PRORATA, [ShareInput(1, D("100"))], [1, 2], {})


def test_prorata_reads_incomes_and_defaults_to_zero():
    shares = build_requested_shares(SharingSplitMode.INCOME_PRORATA, [], [2, 1], {1: D("2000")})
    assert shares == [ShareInput(1, D("2000")), ShareInput(2, D("0"))]


def test_manual_shares_pass_through():
    requested = [ShareInput(1, weight=D("70")), ShareInput(2, weight=D("30"))]
    assert build_requested_shares(SharingSplitMode.MANUAL, requested, [1, 2], {}) == requested


def test_member_without_income_owes_nothing_and_is_fully_reimbursed():
    requested = build_requested_shares(SharingSplitMode.INCOME_PRORATA, [], [1, 2], {1: D("2000")})
    shares = build_terms_shares(SharingSplitMode.INCOME_PRORATA, requested, [1, 2])
    weights = build_split_weights(SharingSplitMode.INCOME_PRORATA, shares)

    assert allocate_total(D("30.00"), weights) == {1: D("30.00"), 2: D("0.00")}

    lines = build_balance_lines(paid_by_member={2: D("30.00")}, weights=weights, carried_in={})
    assert lines[1].net_amount == D("-30.00")
    assert lines[2].net_amount == D("30.00")


from app.models import SharingSplitMode, SharingTermsShare, SharingZeroIncomePolicy

PRORATA = SharingSplitMode.INCOME_PRORATA


def _shares(*incomes: tuple[int, str]) -> list[SharingTermsShare]:
    return [SharingTermsShare(member_id=member_id, declared_income=D(income)) for member_id, income in incomes]


def test_prorata_without_any_income_is_allowed_and_splits_equally():
    requested = build_requested_shares(PRORATA, [], [1, 2], {})
    shares = build_terms_shares(PRORATA, requested, [1, 2])

    weights = build_split_weights(PRORATA, shares)

    assert weights == {1: D("50"), 2: D("50")}


def test_zero_income_policy_defaults_to_reimburse():
    assert resolve_zero_income_policy(PRORATA, None) is SharingZeroIncomePolicy.REIMBURSE
    assert resolve_zero_income_policy(SharingSplitMode.EQUAL, None) is SharingZeroIncomePolicy.REIMBURSE


@pytest.mark.parametrize("mode", [SharingSplitMode.EQUAL, SharingSplitMode.MANUAL])
def test_zero_income_policy_is_rejected_outside_prorata(mode):
    with pytest.raises(InvalidInputError):
        resolve_zero_income_policy(mode, SharingZeroIncomePolicy.EXCLUDE)


def test_reimburse_counts_the_payments_of_a_member_without_income():
    shares = _shares((1, "2000"), (2, "0"))
    weights = build_split_weights(PRORATA, shares)
    excluded = build_excluded_member_ids(PRORATA, SharingZeroIncomePolicy.REIMBURSE, shares)

    lines = build_balance_lines({1: D("10.00"), 2: D("30.00")}, weights, {}, excluded=excluded)

    assert lines[1].due_amount == D("40.00") and lines[1].net_amount == D("-30.00")
    assert lines[2].due_amount == D("0.00") and lines[2].net_amount == D("30.00")


def test_exclude_leaves_the_payments_of_a_member_without_income_out():
    shares = _shares((1, "2000"), (2, "0"))
    weights = build_split_weights(PRORATA, shares)
    excluded = build_excluded_member_ids(PRORATA, SharingZeroIncomePolicy.EXCLUDE, shares)

    lines = build_balance_lines({1: D("10.00"), 2: D("30.00")}, weights, {}, excluded=excluded)

    assert excluded == {2}
    assert lines[1].due_amount == D("10.00") and lines[1].net_amount == D("0.00")
    assert lines[2].paid_amount == D("0") and lines[2].net_amount == D("0.00")


def test_exclude_excludes_nobody_when_nobody_has_income():
    shares = _shares((1, "0"), (2, "0"))
    assert build_excluded_member_ids(PRORATA, SharingZeroIncomePolicy.EXCLUDE, shares) == set()


def test_exclude_only_applies_to_prorata():
    shares = [SharingTermsShare(member_id=1, weight=D("100")), SharingTermsShare(member_id=2, weight=D("0"))]
    assert build_excluded_member_ids(
        SharingSplitMode.MANUAL, SharingZeroIncomePolicy.EXCLUDE, shares) == set()


def test_prorata_is_unavailable_without_any_income():
    assert is_prorata_unavailable(PRORATA, _shares((1, "0"), (2, "0")))
    assert not is_prorata_unavailable(PRORATA, _shares((1, "2000"), (2, "0")))
    assert not is_prorata_unavailable(SharingSplitMode.EQUAL, [])
