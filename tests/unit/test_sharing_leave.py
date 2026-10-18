from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.errors import ConflictError, InvalidInputError, LeaveBlockedError
from app.domain.sharing import (
    build_leaves_on, build_shares_without_member, ensure_can_cancel_leave, ensure_can_request_leave,
    ensure_no_pending_leave, ensure_valid_successor, is_departure_settled, pick_departing_members,
    remove_member_share, build_start_after_leave, ensure_nothing_blocks_leave, ensure_income_not_after_leave,
    list_unsettled_departures,
)
from app.models import (
    SharingGroupMember, SharingMemberStatus, SharingRemainderPolicy, SharingSplitMode, SharingTerms, SharingTermsShare,
)

D = Decimal
ACTIVE, INVITED, LEFT = SharingMemberStatus.ACTIVE, SharingMemberStatus.INVITED, SharingMemberStatus.LEFT
OCTOBER_END = date(2026, 10, 31)


def _member(member_id, status=ACTIVE, leaves_on=None):
    return SharingGroupMember(id=member_id, status=status, leaves_on=leaves_on)


def _shares(mode_weights):
    return [SharingTermsShare(member_id=member_id, weight=weight) for member_id, weight in mode_weights.items()]


def _view(shares):
    return [(share.member_id, share.weight) for share in shares]


@pytest.mark.parametrize("today, expected", [
    (date(2026, 10, 17), OCTOBER_END),
    (date(2026, 10, 1), OCTOBER_END),
    (date(2026, 10, 31), OCTOBER_END),  # the last day still belongs to the month
    (date(2026, 12, 5), date(2026, 12, 31)),
    (date(2028, 2, 10), date(2028, 2, 29)),
])
def test_a_member_leaves_after_the_month_of_the_request(today, expected):
    assert build_leaves_on(today) == expected


def test_an_active_member_can_ask_to_leave():
    ensure_can_request_leave(ACTIVE, leaves_on=None, staying_count=1, archived=False)


@pytest.mark.parametrize("status", [INVITED, LEFT])
def test_only_an_active_member_can_leave(status):
    with pytest.raises(ConflictError, match="active"):
        ensure_can_request_leave(status, leaves_on=None, staying_count=1, archived=False)


def test_a_leave_cannot_be_asked_twice():
    with pytest.raises(ConflictError, match="already"):
        ensure_can_request_leave(ACTIVE, leaves_on=OCTOBER_END, staying_count=1, archived=False)


def test_somebody_must_stay():
    with pytest.raises(ConflictError, match="stays"):
        ensure_can_request_leave(ACTIVE, leaves_on=None, staying_count=0, archived=False)


def test_nobody_leaves_an_archived_group():
    with pytest.raises(ConflictError, match="archived"):
        ensure_can_request_leave(ACTIVE, leaves_on=None, staying_count=1, archived=True)


def test_the_day_after_the_leave_starts_the_next_month():
    assert build_start_after_leave(OCTOBER_END) == date(2026, 11, 1)
    assert build_start_after_leave(date(2028, 2, 29)) == date(2028, 3, 1)


def test_a_pending_leave_can_be_cancelled_until_the_end_of_its_month():
    ensure_can_cancel_leave(OCTOBER_END, today=date(2026, 10, 17), archived=False)
    ensure_can_cancel_leave(OCTOBER_END, today=OCTOBER_END, archived=False)  # the last day still counts


def test_a_leave_cannot_be_cancelled_once_its_month_is_over():
    with pytest.raises(ConflictError, match="over"):
        ensure_can_cancel_leave(OCTOBER_END, today=date(2026, 11, 1), archived=False)


def test_nothing_to_cancel_without_a_leave():
    with pytest.raises(ConflictError, match="not leaving"):
        ensure_can_cancel_leave(None, today=date(2026, 10, 17), archived=False)


def test_nobody_cancels_a_leave_in_an_archived_group():
    with pytest.raises(ConflictError, match="archived"):
        ensure_can_cancel_leave(OCTOBER_END, today=date(2026, 10, 17), archived=True)


def test_a_leave_is_not_blocked_without_transactions_after_its_month():
    ensure_nothing_blocks_leave([], [])


@pytest.mark.parametrize("expenses, incomes", [(1, 0), (0, 1), (2, 1)])
def test_a_leave_is_blocked_by_transactions_after_its_month_and_names_them(expenses, incomes):
    expense_ids = [uuid4() for _ in range(expenses)]
    income_ids = [uuid4() for _ in range(incomes)]

    with pytest.raises(LeaveBlockedError) as raised:
        ensure_nothing_blocks_leave(expense_ids, income_ids)

    assert (raised.value.expense_public_ids, raised.value.income_public_ids) == (expense_ids, income_ids)
    assert isinstance(raised.value, ConflictError)  # still a 409 for a handler that does not know the ids


@pytest.mark.parametrize("leaves_on, booked_on", [
    (None, date(2027, 1, 1)),  # not leaving
    (OCTOBER_END, OCTOBER_END),
    (OCTOBER_END, date(2026, 10, 3)),
])
def test_an_income_up_to_the_end_of_the_month_can_be_allocated(leaves_on, booked_on):
    ensure_income_not_after_leave(leaves_on, booked_on)


def test_a_leaving_member_allocates_no_income_after_the_month():
    with pytest.raises(ConflictError, match="leaving"):
        ensure_income_not_after_leave(OCTOBER_END, date(2026, 11, 1))


def test_somebody_else_than_the_creator_names_no_successor():
    actor = _member(1)
    ensure_valid_successor(actor=actor, actor_is_creator=False, requested=False, successor=None)
    with pytest.raises(InvalidInputError, match="Only the creator"):
        ensure_valid_successor(actor=actor, actor_is_creator=False, requested=True, successor=_member(2))


def test_the_creator_must_name_a_successor_even_with_one_other_member():
    with pytest.raises(InvalidInputError, match="must name"):
        ensure_valid_successor(actor=_member(1), actor_is_creator=True, requested=False, successor=None)


def test_the_creator_names_another_active_member():
    ensure_valid_successor(actor=_member(1), actor_is_creator=True, requested=True, successor=_member(2))


@pytest.mark.parametrize("successor", [
    None,  # not a member of the group
    _member(1),  # the creator himself
    _member(2, INVITED),
    _member(2, LEFT),
    _member(2, ACTIVE, leaves_on=OCTOBER_END),  # leaving too
])
def test_the_successor_must_be_an_active_member_who_stays(successor):
    with pytest.raises(InvalidInputError, match="successor"):
        ensure_valid_successor(actor=_member(1), actor_is_creator=True, requested=True, successor=successor)


def test_rules_are_frozen_while_a_member_leaves():
    ensure_no_pending_leave([None, None])
    with pytest.raises(ConflictError, match="leaving"):
        ensure_no_pending_leave([None, OCTOBER_END])


@pytest.mark.parametrize("mode", [SharingSplitMode.EQUAL, SharingSplitMode.INCOME_PRORATA])
def test_shares_without_a_member_are_new_rows(mode):
    original = _shares({1: None, 2: None, 3: None})

    copies = build_shares_without_member(original, mode, 2)

    assert _view(copies) == [(1, None), (3, None)]
    assert all(copy is not share for copy in copies for share in original)


def test_a_manual_split_shares_the_leavers_weight_pro_rata():
    shares = _shares({1: D("50"), 2: D("20"), 3: D("30")})

    copies = build_shares_without_member(shares, SharingSplitMode.MANUAL, 3)

    assert _view(copies) == [(1, D("71.43")), (2, D("28.57"))]
    assert sum(copy.weight for copy in copies) == D("100.00")


def test_a_manual_leaver_without_weight_changes_nobodys_part():
    shares = _shares({1: D("60"), 2: D("40"), 3: D("0")})

    assert _view(build_shares_without_member(shares, SharingSplitMode.MANUAL, 3)) == [(1, D("60.00")), (2, D("40.00"))]


def test_a_manual_split_cannot_lose_everybody_with_a_weight():
    shares = _shares({1: D("0"), 2: D("0"), 3: D("100")})

    with pytest.raises(ConflictError, match="no weight"):
        build_shares_without_member(shares, SharingSplitMode.MANUAL, 3)


def test_a_split_needs_somebody_left():
    with pytest.raises(ValueError):
        build_shares_without_member(_shares({1: None}), SharingSplitMode.EQUAL, 1)


def test_removing_a_share_in_place_updates_the_other_rows_instead_of_replacing_them():
    terms = SharingTerms(split_mode=SharingSplitMode.MANUAL, shares=_shares({1: D("50"), 2: D("20"), 3: D("30")}))
    first, second, leaver = terms.shares

    remove_member_share(terms, 3)

    assert terms.shares == [first, second]  # the same rows: replacing them would break the uniqueness at flush
    assert _view(terms.shares) == [(1, D("71.43")), (2, D("28.57"))]
    assert leaver.terms is None  # orphan: deleted at flush


def test_removing_the_share_of_somebody_not_covered_changes_nothing():
    terms = SharingTerms(split_mode=SharingSplitMode.EQUAL, shares=_shares({1: None, 2: None}))

    remove_member_share(terms, 9)

    assert _view(terms.shares) == [(1, None), (2, None)]


def test_departing_members_are_those_whose_month_is_closed():
    leaving_in_october = _member(1, leaves_on=OCTOBER_END)
    leaving_in_november = _member(2, leaves_on=date(2026, 11, 30))
    staying = _member(3)
    members = [leaving_in_october, leaving_in_november, staying]

    assert pick_departing_members(members, date(2026, 9, 30)) == []
    assert pick_departing_members(members, OCTOBER_END) == [leaving_in_october]
    assert pick_departing_members(members, date(2026, 11, 30)) == [leaving_in_october, leaving_in_november]


def test_a_departing_member_must_be_settled_before_a_carry():
    residuals = {1: D("12"), 2: D("-12"), 3: D("0")}

    assert not is_departure_settled(residuals, [2], SharingRemainderPolicy.CARRY)
    assert is_departure_settled(residuals, [3], SharingRemainderPolicy.CARRY)
    assert is_departure_settled(residuals, [9], SharingRemainderPolicy.CARRY)  # no line: nothing to carry


def test_a_waiver_leaves_nothing_behind():
    assert is_departure_settled({2: D("-12")}, [2], SharingRemainderPolicy.WAIVE)


def test_the_departures_a_carry_cannot_let_go_are_named():
    residuals = {1: D("12"), 2: D("-12"), 3: D("0")}

    assert list_unsettled_departures(residuals, [2, 1, 3, 9], SharingRemainderPolicy.CARRY) == [1, 2]
    assert list_unsettled_departures(residuals, [3, 9], SharingRemainderPolicy.CARRY) == []


def test_a_waiver_blocks_no_departure():
    assert list_unsettled_departures({2: D("-12")}, [2], SharingRemainderPolicy.WAIVE) == []
