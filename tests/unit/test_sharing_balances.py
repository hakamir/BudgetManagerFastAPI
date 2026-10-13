from decimal import Decimal

import pytest

from app.domain.sharing import BalanceLine, allocate_total, build_balance_lines, build_snapshot_lines
from app.models import SharingPeriodBalance

D = Decimal


# ---------------------------------------------------------------------------
# allocate_total
# ---------------------------------------------------------------------------


def test_equal_weights_split_evenly():
    assert allocate_total(D("100.00"), {1: D(1), 2: D(1)}) == {1: D("50.00"), 2: D("50.00")}


def test_the_odd_cent_goes_to_the_lowest_member_id_on_a_tie():
    assert allocate_total(D("100.00"), {3: D(1), 1: D(1), 2: D(1)}) == {1: D("33.34"), 2: D("33.33"), 3: D("33.33")}


def test_weights_are_relative_so_percentages_and_incomes_work():
    assert allocate_total(D("90.00"), {1: D(2000), 2: D(1000)}) == {1: D("60.00"), 2: D("30.00")}
    assert allocate_total(D("100.00"), {1: D("70"), 2: D("30")}) == {1: D("70.00"), 2: D("30.00")}


def test_the_largest_remainder_gets_the_extra_cent():
    # 10.00 * 1/3, 1/3, 1/3 is fine; 0.05 with weights 1:2 -> 0.0166.. and 0.0333.. cents-wise 2 and 3
    assert allocate_total(D("0.05"), {1: D(1), 2: D(2)}) == {1: D("0.02"), 2: D("0.03")}


@pytest.mark.parametrize("total", ["0.01", "0.02", "99.99", "100.00", "1234.57", "-100.00", "-0.01", "0.00"])
@pytest.mark.parametrize("weights", [{1: D(1), 2: D(1), 3: D(1)}, {1: D(7), 2: D(5), 3: D(3), 4: D(1)}, {5: D(1)}])
def test_the_parts_always_add_up_to_the_total(total, weights):
    parts = allocate_total(D(total), weights)

    assert sum(parts.values(), D(0)) == D(total)
    assert set(parts) == set(weights)


def test_a_negative_total_splits_with_the_opposite_sign():
    assert allocate_total(D("-100.00"), {1: D(1), 2: D(1), 3: D(1)}) == {1: D("-33.34"), 2: D("-33.33"), 3: D("-33.33")}


def test_zero_total_gives_zero_parts_without_negative_zero():
    parts = allocate_total(D("0.00"), {1: D(1), 2: D(1)})

    assert parts == {1: D("0.00"), 2: D("0.00")}
    assert all(str(part) == "0.00" for part in parts.values())


def test_a_zero_weight_member_owes_nothing():
    assert allocate_total(D("10.00"), {1: D(1), 2: D(0)}) == {1: D("10.00"), 2: D("0.00")}


@pytest.mark.parametrize("weights", [{}, {1: D(0), 2: D(0)}, {1: D(-1), 2: D(2)}])
def test_invalid_weights_are_refused(weights):
    with pytest.raises(ValueError):
        allocate_total(D("10.00"), weights)


def test_a_total_that_is_not_a_multiple_of_a_cent_is_refused():
    with pytest.raises(ValueError):
        allocate_total(D("10.005"), {1: D(1)})


# ---------------------------------------------------------------------------
# build_balance_lines
# ---------------------------------------------------------------------------


def test_the_reference_example_a_owes_b_one_hundred():
    """A spent 800, B spent 1000, equal split: each owes 900, so A owes B 100."""
    lines = build_balance_lines({1: D("800"), 2: D("1000")}, {1: D(50), 2: D(50)}, {})

    assert (lines[1].due_amount, lines[1].net_amount) == (D("900"), D("-100"))
    assert (lines[2].due_amount, lines[2].net_amount) == (D("900"), D("100"))


def test_nets_add_up_to_zero_even_when_the_split_is_not_exact():
    lines = build_balance_lines({1: D("100.00")}, {1: D(1), 2: D(1), 3: D(1)}, {})

    assert [lines[i].due_amount for i in (1, 2, 3)] == [D("33.34"), D("33.33"), D("33.33")]
    assert sum(line.net_amount for line in lines.values()) == 0


def test_a_member_without_expense_still_gets_a_line():
    lines = build_balance_lines({1: D("100")}, {1: D(1), 2: D(1)}, {})

    assert lines[2].paid_amount == 0
    assert lines[2].net_amount == D("-50")


def test_carried_in_is_added_to_the_net():
    lines = build_balance_lines({1: D("100"), 2: D("100")}, {1: D(1), 2: D(1)}, {1: D("0.02"), 2: D("-0.02")})

    assert (lines[1].net_amount, lines[2].net_amount) == (D("0.02"), D("-0.02"))
    assert (lines[1].carried_in_amount, lines[2].carried_in_amount) == (D("0.02"), D("-0.02"))


def test_a_member_who_only_carries_a_residual_is_kept_with_nothing_due():
    lines = build_balance_lines({1: D("50")}, {1: D(1)}, {2: D("-0.05"), 1: D("0.05")})

    assert lines[2].due_amount == 0
    assert lines[2].net_amount == D("-0.05")


def test_settled_amounts_are_reported_but_do_not_change_the_net():
    lines = build_balance_lines({1: D("100")}, {1: D(1), 2: D(1)}, {}, {1: D("40"), 2: D("-40")})

    assert (lines[1].settled_amount, lines[2].settled_amount) == (D("40"), D("-40"))
    assert (lines[1].net_amount, lines[2].net_amount) == (D("50"), D("-50"))


def test_a_payer_without_a_share_is_refused():
    with pytest.raises(ValueError, match="without a share"):
        build_balance_lines({122: D("50")}, {12: D(1)}, {})  # user id passed instead of member id


def test_lines_come_out_in_member_id_order():
    lines = build_balance_lines({}, {9: D(1), 3: D(1), 5: D(1)}, {})

    assert list(lines) == [3, 5, 9]


def test_no_members_and_no_payments_gives_no_lines():
    assert build_balance_lines({}, {}, {}) == {}


def test_snapshot_lines_keep_the_frozen_amounts_ordered_by_member():
    later = SharingPeriodBalance(
        member_id=3, paid_amount=D("0"), due_amount=D("20"), carried_in_amount=D("0"), settled_amount=D("0"),
        carried_out_amount=D("-20"), waived_amount=D("0"))
    first = SharingPeriodBalance(
        member_id=2, paid_amount=D("40"), due_amount=D("25"), carried_in_amount=D("1"), settled_amount=D("3"),
        carried_out_amount=D("0"), waived_amount=D("13"))

    assert build_snapshot_lines([later, first]) == [
        BalanceLine(2, D("40"), D("25"), D("1"), D("3"), D("16"), D("0"), D("13")),
        BalanceLine(3, D("0"), D("20"), D("0"), D("0"), D("-20"), D("-20"), D("0")),
    ]
