from decimal import Decimal

import pytest

from app.domain.errors import InvalidInputError
from app.domain.sharing import (
    ShareInput, allocate_total, build_balance_lines, build_requested_shares,
    build_split_weights, build_terms_shares,
)
from app.models import SharingSplitMode

D = Decimal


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


def test_prorata_without_any_income_is_rejected():
    requested = build_requested_shares(SharingSplitMode.INCOME_PRORATA, [], [1, 2], {})
    with pytest.raises(InvalidInputError):
        build_terms_shares(SharingSplitMode.INCOME_PRORATA, requested, [1, 2])


def test_member_without_income_owes_nothing_and_is_fully_reimbursed():
    requested = build_requested_shares(SharingSplitMode.INCOME_PRORATA, [], [1, 2], {1: D("2000")})
    shares = build_terms_shares(SharingSplitMode.INCOME_PRORATA, requested, [1, 2])
    weights = build_split_weights(SharingSplitMode.INCOME_PRORATA, shares)

    assert allocate_total(D("30.00"), weights) == {1: D("30.00"), 2: D("0.00")}

    lines = build_balance_lines(paid_by_member={2: D("30.00")}, weights=weights, carried_in={})
    assert lines[1].net_amount == D("-30.00")
    assert lines[2].net_amount == D("30.00")