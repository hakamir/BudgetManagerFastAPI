import random
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

import app.domain.sharing as sharing_domain
from app.domain.errors import ConflictError, InvalidInputError, NotFoundError
from app.domain.sharing import BalanceLine, DeclaredTransfer
from app.models import (
    SharingClosureStatus, SharingMemberStatus, SharingPeriod, SharingPeriodBalance, SharingPeriodStatus,
    SharingRemainderPolicy, SharingSettlementStatus, SharingSettlement,
)

D = Decimal
ALICE, BOB, CLARA = 1, 2, 3
CARRY = SharingRemainderPolicy.CARRY
WAIVE = SharingRemainderPolicy.WAIVE


def live(member_id: int, paid: str, due: str) -> BalanceLine:
    """A line as an open period computes it: paid and due only."""
    return BalanceLine(member_id, D(paid), D(due), D("0"), D("0"), D(paid) - D(due))


def pair(alice_paid: str, bob_owes: str) -> dict[int, BalanceLine]:
    """Alice paid `alice_paid` and Bob owes `bob_owes` for the period: Alice is owed it, Bob owes it."""
    return {
        ALICE: live(ALICE, alice_paid, str(D(alice_paid) - D(bob_owes))),
        BOB: live(BOB, "0", bob_owes),
    }


def assert_chain_is_consistent(closed_periods):
    for lines in closed_periods:
        for line in lines.values():
            assert line.paid_amount - line.due_amount + line.carried_in_amount == line.net_amount
            residual = line.net_amount - line.settled_amount
            assert residual == line.carried_out_amount + line.waived_amount
            assert line.carried_out_amount == 0 or line.waived_amount == 0
    last = closed_periods[-1]
    assert sum(line.carried_out_amount + line.waived_amount for line in last.values()) == 0
    for before, after in zip(closed_periods, closed_periods[1:]):
        for member_id, line in after.items():
            assert line.carried_in_amount == before[member_id].carried_out_amount


def test_one_transfer_settles_the_three_periods_it_covers():
    # Bob owes Alice 50, 120 and 30: he transfers 200 for the three periods.
    closed = sharing_domain.build_closure_lines(
        [pair("100", "50"), pair("240", "120"), pair("60", "30")], {},
        [DeclaredTransfer(BOB, ALICE, D("200"))], CARRY,
    )

    assert_chain_is_consistent(closed)
    first, second, third = closed
    assert (first[BOB].carried_out_amount, first[ALICE].carried_out_amount) == (D("-50"), D("50"))
    assert (second[BOB].carried_in_amount, second[BOB].carried_out_amount) == (D("-50"), D("-170"))
    assert (third[BOB].carried_in_amount, third[BOB].net_amount, third[BOB].settled_amount) == (
        D("-170"), D("-200"), D("-200"))
    assert (third[BOB].carried_out_amount, third[BOB].waived_amount) == (D("0"), D("0"))
    assert (third[ALICE].settled_amount, third[ALICE].carried_out_amount) == (D("200"), D("0"))


def test_transfers_with_opposite_directions_net_out_across_the_periods():
    # June Alice owes 30, July Bob owes 10, August Alice owes 20, September Bob owes 30: Alice owes 10 in total.
    june = pair("0", "-30")  # Bob paid nothing but is owed: Alice owes Bob 30
    july = pair("20", "10")  # Bob owes Alice 10
    august = pair("0", "-20")
    september = pair("60", "30")

    closed = sharing_domain.build_closure_lines(
        [june, july, august, september], {}, [DeclaredTransfer(ALICE, BOB, D("10"))], CARRY)

    assert_chain_is_consistent(closed)
    assert [lines[ALICE].carried_out_amount for lines in closed] == [D("-30"), D("-20"), D("-40"), D("0")]
    assert closed[-1][ALICE].net_amount == D("-10")
    assert closed[-1][ALICE].settled_amount == D("-10")


def test_a_partial_transfer_carries_the_rest_to_the_next_period():
    [closed] = sharing_domain.build_closure_lines(
        [pair("200", "100")], {}, [DeclaredTransfer(BOB, ALICE, D("50"))], CARRY)

    assert (closed[BOB].carried_out_amount, closed[BOB].waived_amount) == (D("-50"), D("0"))
    assert (closed[ALICE].carried_out_amount, closed[ALICE].waived_amount) == (D("50"), D("0"))


def test_a_partial_transfer_can_be_waived():
    [closed] = sharing_domain.build_closure_lines(
        [pair("200", "100")], {}, [DeclaredTransfer(BOB, ALICE, D("50"))], WAIVE)

    assert_chain_is_consistent([closed])
    assert (closed[BOB].carried_out_amount, closed[BOB].waived_amount) == (D("0"), D("-50"))
    assert (closed[ALICE].carried_out_amount, closed[ALICE].waived_amount) == (D("0"), D("50"))


def test_an_overpayment_is_kept_and_carried_as_a_positive_balance():
    [closed] = sharing_domain.build_closure_lines(
        [pair("99.34", "49.67")], {}, [DeclaredTransfer(BOB, ALICE, D("50"))], CARRY)

    assert closed[BOB].carried_out_amount == D("0.33")
    assert closed[ALICE].carried_out_amount == D("-0.33")


def test_an_overpayment_can_be_waived_too():
    [closed] = sharing_domain.build_closure_lines(
        [pair("99.34", "49.67")], {}, [DeclaredTransfer(BOB, ALICE, D("50"))], WAIVE)

    assert (closed[BOB].carried_out_amount, closed[BOB].waived_amount) == (D("0"), D("0.33"))


def test_without_any_transfer_the_whole_balance_follows_the_policy():
    carried = sharing_domain.build_closure_lines([pair("100", "50")], {}, [], CARRY)[-1]
    waived = sharing_domain.build_closure_lines([pair("100", "50")], {}, [], WAIVE)[-1]

    assert carried[BOB].carried_out_amount == D("-50")
    assert (waived[BOB].carried_out_amount, waived[BOB].waived_amount) == (D("0"), D("-50"))


def test_waiving_only_concerns_the_last_period_of_the_chain():
    first, last = sharing_domain.build_closure_lines([pair("100", "50"), pair("240", "120")], {}, [], WAIVE)

    assert (first[BOB].carried_out_amount, first[BOB].waived_amount) == (D("-50"), D("0"))
    assert (last[BOB].carried_in_amount, last[BOB].waived_amount, last[BOB].carried_out_amount) == (
        D("-50"), D("-170"), D("0"))


def test_what_the_closed_period_before_carried_out_enters_the_first_period():
    [closed] = sharing_domain.build_closure_lines(
        [pair("100", "50")], {BOB: D("0.25"), ALICE: D("-0.25")}, [DeclaredTransfer(BOB, ALICE, D("49.75"))], CARRY)

    assert_chain_is_consistent([closed])
    assert (closed[BOB].carried_in_amount, closed[BOB].net_amount) == (D("0.25"), D("-49.75"))
    assert closed[BOB].carried_out_amount == D("0")


def test_a_member_absent_from_a_period_still_gets_a_line():
    closed = sharing_domain.build_closure_lines(
        [{ALICE: live(ALICE, "10", "10")}, pair("100", "50")], {}, [], CARRY)

    assert set(closed[0]) == set(closed[1]) == {ALICE, BOB}
    assert closed[0][BOB].net_amount == D("0")


def test_a_closure_needs_a_period():
    with pytest.raises(ValueError):
        sharing_domain.build_closure_lines([], {}, [], CARRY)


def test_residuals_before_any_transfer():
    assert sharing_domain.build_lot_residuals([pair("100", "50"), pair("60", "30")], {}) == {
        ALICE: D("80"), BOB: D("-80")}


def test_suggested_transfers_pair_the_biggest_debtor_with_the_biggest_creditor():
    assert sharing_domain.build_suggested_transfers({ALICE: D("60"), BOB: D("-40"), CLARA: D("-20")}) == [
        DeclaredTransfer(BOB, ALICE, D("40")), DeclaredTransfer(CLARA, ALICE, D("20"))]


def test_suggested_transfers_break_ties_by_member_id():
    assert sharing_domain.build_suggested_transfers({1: D("-10"), 2: D("-10"), 3: D("20")}) == [
        DeclaredTransfer(1, 3, D("10")), DeclaredTransfer(2, 3, D("10"))]


def test_suggested_transfers_of_a_balanced_group_are_empty():
    assert sharing_domain.build_suggested_transfers({ALICE: D("0"), BOB: D("0")}) == []


@pytest.mark.parametrize("seed", range(200))
def test_suggested_transfers_always_settle_everybody_with_at_most_n_minus_one_transfers(seed):
    rng = random.Random(seed)
    size = rng.randint(2, 7)
    cents = [rng.randint(-50_000, 50_000) for _ in range(size - 1)]
    cents.append(-sum(cents))
    residuals = {member_id: D(amount) / 100 for member_id, amount in enumerate(cents, start=1)}

    transfers = sharing_domain.build_suggested_transfers(residuals)

    after = dict(residuals)
    for transfer in transfers:
        assert transfer.amount > 0
        after[transfer.from_member_id] += transfer.amount
        after[transfer.to_member_id] -= transfer.amount
    assert all(value == 0 for value in after.values())
    assert len(transfers) <= size - 1
    assert transfers == sharing_domain.build_suggested_transfers(residuals)  # deterministic


def test_a_transfer_goes_from_a_debtor_to_a_creditor():
    residuals = {ALICE: D("50"), BOB: D("-50")}

    sharing_domain.ensure_transfer_direction(residuals, BOB, ALICE)
    with pytest.raises(ConflictError):
        sharing_domain.ensure_transfer_direction(residuals, ALICE, BOB)


def test_a_balanced_member_cannot_declare_a_transfer():
    residuals = {ALICE: D("50"), BOB: D("0"), CLARA: D("-50")}

    with pytest.raises(ConflictError, match="owes something"):
        sharing_domain.ensure_transfer_direction(residuals, BOB, ALICE)


def test_a_transfer_cannot_go_to_a_balanced_member():
    residuals = {ALICE: D("0"), BOB: D("-50"), CLARA: D("50")}

    with pytest.raises(ConflictError, match="is owed something"):
        sharing_domain.ensure_transfer_direction(residuals, BOB, ALICE)


def test_the_suggested_amount_is_bounded_by_both_sides():
    residuals = {ALICE: D("60"), BOB: D("-40"), CLARA: D("-20")}

    assert sharing_domain.pick_suggested_amount(residuals, BOB, ALICE) == D("40")
    assert sharing_domain.pick_suggested_amount(residuals, CLARA, ALICE) == D("20")


def test_carried_in_is_read_from_the_snapshot_of_the_closed_period():
    balances = [
        SharingPeriodBalance(member_id=ALICE, carried_out_amount=D("0.25")),
        SharingPeriodBalance(member_id=BOB, carried_out_amount=D("-0.25")),
        SharingPeriodBalance(member_id=CLARA, carried_out_amount=D("0")),
    ]

    assert sharing_domain.build_carried_in(balances) == {ALICE: D("0.25"), BOB: D("-0.25")}


def period(period_id, starts_on, ends_on, status=SharingPeriodStatus.OPEN):
    return SharingPeriod(id=period_id, starts_on=starts_on, ends_on=ends_on, status=status)


@pytest.fixture
def periods():
    return [
        period(1, date(2026, 6, 1), date(2026, 6, 30)),
        period(2, date(2026, 7, 1), date(2026, 7, 31)),
        period(3, date(2026, 8, 1), date(2026, 8, 31)),
        period(4, date(2026, 9, 1), date(2026, 9, 30)),
    ]


TODAY = date(2026, 9, 15)


def test_the_oldest_periods_can_be_closed_together(periods):
    assert [p.id for p in sharing_domain.pick_closure_periods(periods, {2, 1}, TODAY)] == [1, 2]
    assert [p.id for p in sharing_domain.pick_closure_periods(periods, [1, 2, 3], TODAY)] == [1, 2, 3]


def test_a_period_unknown_to_the_open_periods_is_refused_as_such(periods):
    with pytest.raises(ConflictError, match="open periods"):
        sharing_domain.pick_closure_periods(periods, {99}, TODAY)
    with pytest.raises(ConflictError, match="open periods"):
        sharing_domain.pick_closure_periods(periods, {1, 99}, TODAY)


def test_a_period_cannot_be_closed_before_the_older_ones(periods):
    with pytest.raises(ConflictError):
        sharing_domain.pick_closure_periods(periods, {3}, TODAY)
    with pytest.raises(ConflictError):
        sharing_domain.pick_closure_periods(periods, {1, 3}, TODAY)


def test_a_closed_period_leaves_the_prefix_to_the_next_one(periods):
    periods[0].status = SharingPeriodStatus.CLOSED
    open_periods = [p for p in periods if p.status is SharingPeriodStatus.OPEN]

    assert [p.id for p in sharing_domain.pick_closure_periods(open_periods, {2}, TODAY)] == [2]
    with pytest.raises(ConflictError):
        sharing_domain.pick_closure_periods(open_periods, {1}, TODAY)  # not open any more


def test_the_current_and_future_periods_cannot_be_closed(periods):
    with pytest.raises(ConflictError):
        sharing_domain.pick_closure_periods(periods, {1, 2, 3, 4}, TODAY)


def test_a_period_is_over_the_day_after_its_last_day(periods):
    with pytest.raises(ConflictError):
        sharing_domain.pick_closure_periods(periods, {1, 2, 3, 4}, date(2026, 9, 30))

    assert len(sharing_domain.pick_closure_periods(periods, {1, 2, 3, 4}, date(2026, 10, 1))) == 4


def test_a_closure_covers_at_least_one_period(periods):
    with pytest.raises(InvalidInputError):
        sharing_domain.pick_closure_periods(periods, set(), TODAY)


def test_the_previous_period_ends_the_day_before(periods):
    assert sharing_domain.pick_previous_period(periods, periods[2]) is periods[1]
    assert sharing_domain.pick_previous_period(periods, periods[0]) is None


@pytest.mark.parametrize("status, archived", [
    (SharingMemberStatus.INVITED, False), (SharingMemberStatus.LEFT, False), (SharingMemberStatus.ACTIVE, True),
])
def test_only_active_members_of_a_live_group_manage_closures(status, archived):
    with pytest.raises(ConflictError):
        sharing_domain.ensure_can_manage_closures(status, archived=archived)

    sharing_domain.ensure_can_manage_closures(SharingMemberStatus.ACTIVE, archived=False)


@pytest.mark.parametrize("status", [
    SharingClosureStatus.SUSPENDED, SharingClosureStatus.COMPLETED, SharingClosureStatus.CANCELLED,
])
def test_only_a_pending_closure_can_be_confirmed(status):
    with pytest.raises(ConflictError):
        sharing_domain.ensure_closure_confirmable(status)

    sharing_domain.ensure_closure_confirmable(SharingClosureStatus.PENDING)


def test_only_a_suspended_closure_can_be_resumed():
    sharing_domain.ensure_closure_resumable(SharingClosureStatus.SUSPENDED)
    for status in (SharingClosureStatus.PENDING, SharingClosureStatus.COMPLETED, SharingClosureStatus.CANCELLED):
        with pytest.raises(ConflictError):
            sharing_domain.ensure_closure_resumable(status)


def test_a_closure_is_cancelled_until_it_is_decided():
    sharing_domain.ensure_closure_cancellable(SharingClosureStatus.PENDING)
    sharing_domain.ensure_closure_cancellable(SharingClosureStatus.SUSPENDED)
    for status in (SharingClosureStatus.COMPLETED, SharingClosureStatus.CANCELLED):
        with pytest.raises(ConflictError):
            sharing_domain.ensure_closure_cancellable(status)


AWAITING = SharingSettlementStatus.AWAITING_CONFIRMATION
REQUESTED = SharingSettlementStatus.REQUESTED
CANCELLED = SharingSettlementStatus.CANCELLED


@pytest.mark.parametrize("confirmed, statuses, expected", [
    ({1, 2}, [], True),  # no transfer: everybody confirmed
    ({1, 2}, [AWAITING], True),
    ({1}, [], False),  # somebody did not confirm
    ({1, 2}, [REQUESTED], False),  # a creditor has not chosen the receiving account
    ({1, 2}, [AWAITING, CANCELLED], True),  # a withdrawn transfer does not wait for anything
    ({1, 2, 3}, [AWAITING], True),  # a member who left may have confirmed: extra confirmations are fine
])
def test_a_closure_is_ready_when_everybody_confirmed_and_every_transfer_has_its_account(confirmed, statuses, expected):
    assert sharing_domain.is_closure_ready([1, 2], confirmed, statuses) is expected


def settlement(from_member_id, to_member_id, amount, status=AWAITING):
    return SharingSettlement(
        from_member_id=from_member_id, to_member_id=to_member_id, amount=D(amount), status=status)


def test_the_declared_transfers_are_the_ones_that_were_not_cancelled():
    settlements = [
        settlement(BOB, ALICE, "30"),
        settlement(BOB, ALICE, "10", REQUESTED),
        settlement(CLARA, ALICE, "99", CANCELLED),
    ]

    assert sharing_domain.build_declared_transfers(settlements) == [
        DeclaredTransfer(BOB, ALICE, D("30")), DeclaredTransfer(BOB, ALICE, D("10"))]


def test_residuals_follow_the_declared_transfers():
    lines = [pair("100", "50")]

    assert sharing_domain.build_lot_residuals(lines, {}, [DeclaredTransfer(BOB, ALICE, D("30"))]) == {
        ALICE: D("20"), BOB: D("-20")}
    assert sharing_domain.build_lot_residuals(lines, {}, [DeclaredTransfer(BOB, ALICE, D("60"))]) == {
        ALICE: D("-10"), BOB: D("10")}


@pytest.mark.parametrize("status", [
    SharingClosureStatus.SUSPENDED, SharingClosureStatus.COMPLETED, SharingClosureStatus.CANCELLED,
])
def test_transfers_change_only_while_the_closure_is_pending(status):
    with pytest.raises(ConflictError):
        sharing_domain.ensure_closure_editable(status)

    sharing_domain.ensure_closure_editable(SharingClosureStatus.PENDING)


class _Member:
    def __init__(self, member_id, public_id, status=SharingMemberStatus.ACTIVE):
        self.id = member_id
        self.status = status
        self.user = type("User", (), {"public_id": public_id})()


def test_an_active_member_is_found_by_the_public_id_of_his_user():
    alice, bob, left = uuid4(), uuid4(), uuid4()
    members = [_Member(1, alice), _Member(2, bob), _Member(3, left, SharingMemberStatus.LEFT)]

    assert sharing_domain.pick_active_member_by_public_id(members, bob).id == 2
    with pytest.raises(NotFoundError):
        sharing_domain.pick_active_member_by_public_id(members, left)
    with pytest.raises(NotFoundError):
        sharing_domain.pick_active_member_by_public_id(members, uuid4())


def test_a_transfer_is_dated_up_to_today():
    sharing_domain.ensure_transfer_date(date(2026, 10, 5), date(2026, 10, 5))
    sharing_domain.ensure_transfer_date(date(2026, 9, 1), date(2026, 10, 5))
    with pytest.raises(InvalidInputError):
        sharing_domain.ensure_transfer_date(date(2026, 10, 6), date(2026, 10, 5))


@pytest.mark.parametrize("status", [AWAITING, SharingSettlementStatus.CONFIRMED, CANCELLED])
def test_only_a_requested_transfer_awaits_its_account(status):
    with pytest.raises(ConflictError, match="already accepted"):
        sharing_domain.ensure_transfer_awaiting_account(status)

    sharing_domain.ensure_transfer_awaiting_account(REQUESTED)


def test_the_receiver_accepts_and_the_declarer_withdraws():
    sharing_domain.ensure_transfer_receiver(ALICE, ALICE)
    sharing_domain.ensure_transfer_declarer(BOB, BOB)
    with pytest.raises(ConflictError, match="receives"):
        sharing_domain.ensure_transfer_receiver(ALICE, BOB)
    with pytest.raises(ConflictError, match="declared"):
        sharing_domain.ensure_transfer_declarer(BOB, ALICE)


def test_a_transfer_needs_two_different_accounts():
    sharing_domain.ensure_distinct_accounts(1, 2)
    with pytest.raises(ConflictError):
        sharing_domain.ensure_distinct_accounts(1, 1)


def test_the_label_and_the_description_of_a_settlement_transfer():
    september = period(1, date(2026, 9, 1), date(2026, 9, 30))
    october = period(2, date(2026, 10, 1), date(2026, 10, 31))

    assert sharing_domain.build_settlement_label("Home") == "Settlement – Home"
    assert len(sharing_domain.build_settlement_label("x" * 200)) == 120
    assert sharing_domain.build_settlement_description([october, september]) == "Periods 2026-09, 2026-10"
