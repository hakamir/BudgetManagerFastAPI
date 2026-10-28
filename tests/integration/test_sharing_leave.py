from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.domain.errors import ConflictError, InvalidInputError, LeaveBlockedError, NotFoundError
from app.models import (
    SharingClosure, SharingClosureStatus, SharingGroupMember, SharingMemberStatus, SharingPeriod,
    SharingRemainderPolicy, SharingSplitMode, SharingTerms, SharingTermsShare, SharingTermsStatus,
    SharingZeroIncomePolicy, TransactionKind,
)
from app.repositories import sharing as sharing_repo
from app.models.category import CategoryType
from app.schemas.sharing import (
    SharingClosureWrite, SharingIncomeAllocationWrite, SharingInvitationWrite, SharingInviteWrite, SharingLeaveWrite,
    SharingPeriodsWrite, SharingTermsVoteWrite, SharingTermsWrite, SharingTransactionsWrite, SharingTransferWrite,
    SharingTransferAcceptWrite,
)
from app.schemas.transaction import TransactionEntryWrite
from app.services import sharing as sharing_service
from app.services import sharing_closures as closure_service
from app.services.transactions import create_transactions
from tests.factories import make_account, make_category, make_user

TODAY = date(2026, 9, 15)
NOW = datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc)
SEPTEMBER_END = date(2026, 9, 30)
OCTOBER = date(2026, 10, 2)  # September is over, October is not
OCTOBER_NOW = datetime(2026, 10, 2, 10, 0, tzinfo=timezone.utc)


def _join(db, owner, group, guest):
    sharing_service.invite_sharing_member(
        db, user_id=owner.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=guest.email),
        today=TODAY,
    )
    sharing_service.respond_to_invitation(
        db, user_id=guest.id, group_public_id=group.public_id,
        payload=SharingInvitationWrite(response="accept"), now=NOW, today=TODAY,
    )


def _view(db, user, group):
    return sharing_service.get_sharing_group(db, user_id=user.id, public_id=group.public_id, today=TODAY)


def _membership(db, group, user):
    return db.scalars(select(SharingGroupMember).where(
        SharingGroupMember.group_id == group.id, SharingGroupMember.user_id == user.id)).one()


def _leave(db, user, group, successor=None, today=TODAY):
    return sharing_service.request_group_leave(
        db, user_id=user.id, group_public_id=group.public_id, today=today, now=NOW,
        payload=SharingLeaveWrite(successor_user_public_id=successor.public_id if successor else None),
    )


def _cancel_leave(db, user, group, today=TODAY):
    return sharing_service.cancel_group_leave(db, user_id=user.id, group_public_id=group.public_id, today=today)


def _period_starting(db, group, starts_on):
    return db.scalars(select(SharingPeriod).where(
        SharingPeriod.group_id == group.id, SharingPeriod.starts_on == starts_on)).one()


def _add_next_period(db, owner, group):
    """The group is created with September only: October is created the way a user does."""
    sharing_service.create_future_periods(
        db, user_id=owner.id, group_public_id=group.public_id, payload=SharingPeriodsWrite(count=1), today=TODAY,
    )


def _share_user_ids(db, group, terms):
    member_ids = {share.member_id for share in terms.shares}
    members = db.scalars(select(SharingGroupMember).where(SharingGroupMember.group_id == group.id))
    return {member.user_id for member in members if member.id in member_ids}


def _terms_statuses(db, group):
    rows = db.scalars(select(SharingTerms).where(SharingTerms.group_id == group.id)).all()
    return sorted(terms.status.value for terms in rows)


def _propose_equal(db, user, group, target):
    return sharing_service.propose_sharing_terms(
        db, user_id=user.id, group_public_id=group.public_id, today=TODAY, now=NOW,
        payload=SharingTermsWrite(target_period_public_id=target.public_id, split_mode=SharingSplitMode.EQUAL),
    )


def _approve_pending(db, user, group):
    pending = db.scalars(select(SharingTerms).where(
        SharingTerms.group_id == group.id, SharingTerms.status == SharingTermsStatus.PENDING)).one()
    sharing_service.vote_on_sharing_terms(
        db, user_id=user.id, group_public_id=group.public_id, terms_public_id=pending.public_id,
        payload=SharingTermsVoteWrite(approved=True), today=TODAY, now=NOW,
    )


def _expense(db, user, group, amount="100", booked_on=date(2026, 9, 10)):
    [created] = create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal(amount), currency="EUR", label="Groceries",
        booked_on=booked_on, account_public_id=make_account(db, user).public_id,
        category_public_id=make_category(db).public_id, sharing_group_public_id=group.public_id,
    )], "en-US")
    return created


def _income(db, user, booked_on, amount="1000"):
    [created] = create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.INCOME, amount=Decimal(amount), currency="EUR", label="Salary",
        booked_on=booked_on, account_public_id=make_account(db, user).public_id,
        category_public_id=make_category(db, category_type=CategoryType.INCOME).public_id,
    )], "en-US")
    return created


def _allocate(db, user, group, income, amount="100"):
    return sharing_service.update_income_allocation(
        db, user_id=user.id, group_public_id=group.public_id, transaction_public_id=income.public_id,
        payload=SharingIncomeAllocationWrite(amount=Decimal(amount)),
    )


def _close_september(db, user, group, policy, transfers=()):
    september = _period_starting(db, group, date(2026, 9, 1))
    return closure_service.create_closure(
        db, user_id=user.id, group_public_id=group.public_id, today=OCTOBER, now=OCTOBER_NOW,
        payload=SharingClosureWrite(
            period_public_ids=[september.public_id], remainder_policy=policy, transfers=list(transfers)),
    )


def _closure_of(db, group):
    return db.scalars(select(SharingClosure).where(SharingClosure.group_id == group.id)).one()


def _confirm(db, user, group):
    return closure_service.confirm_closure(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=_closure_of(db, group).public_id,
        today=OCTOBER, now=OCTOBER_NOW,
    )


def _confirm_closure(db, user, group):
    _confirm(db, user, group)
    return _closure_of(db, group)


# --- Asking to leave -------------------------------------------------------------------------------------------


def test_a_member_who_asks_to_leave_stays_active_until_the_end_of_the_month(db, alice, bob, group):
    _join(db, alice, group, bob)

    _leave(db, bob, group)

    membership = _membership(db, group, bob)
    assert (membership.status, membership.leaves_on, membership.left_at) == (
        SharingMemberStatus.ACTIVE, SEPTEMBER_END, None)


def test_the_other_members_see_who_is_leaving(db, alice, bob, group):
    _join(db, alice, group, bob)
    _leave(db, bob, group)

    leaves_on = {member.user_public_id: member.leaves_on for member in _view(db, alice, group).members}

    assert leaves_on == {alice.public_id: None, bob.public_id: SEPTEMBER_END}


def test_the_periods_after_the_leave_follow_rules_without_the_member(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)

    _leave(db, bob, group)

    september, october = (_period_starting(db, group, date(2026, month, 1)) for month in (9, 10))
    assert _share_user_ids(db, group, september.terms) == {alice.id, bob.id}  # bob stays in the month he leaves after
    assert _share_user_ids(db, group, october.terms) == {alice.id}
    _expense(db, alice, group, booked_on=date(2026, 10, 10))
    with pytest.raises(ConflictError):
        _expense(db, bob, group, booked_on=date(2026, 10, 10))


def test_accepted_rules_to_come_lose_the_share_in_place(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)
    _propose_equal(db, alice, group, _period_starting(db, group, date(2026, 10, 1)))
    _approve_pending(db, bob, group)
    october_terms_id = _period_starting(db, group, date(2026, 10, 1)).terms_id
    statuses_before = _terms_statuses(db, group)

    _leave(db, bob, group)

    october = _period_starting(db, group, date(2026, 10, 1))
    assert october.terms_id == october_terms_id  # the same rules, edited: no period used them yet
    assert _share_user_ids(db, group, october.terms) == {alice.id}
    assert _terms_statuses(db, group) == statuses_before


def test_a_pending_proposal_is_cancelled_when_a_member_asks_to_leave(db, alice, bob, group):
    _join(db, alice, group, bob)
    _propose_equal(db, alice, group, _period_starting(db, group, date(2026, 9, 1)))
    assert _view(db, alice, group).pending_terms is not None

    _leave(db, bob, group)

    assert _view(db, alice, group).pending_terms is None


def test_rules_cannot_be_proposed_while_a_member_is_leaving(db, alice, bob, group):
    _join(db, alice, group, bob)
    _leave(db, bob, group)

    with pytest.raises(ConflictError, match="leaving"):
        _propose_equal(db, alice, group, _period_starting(db, group, date(2026, 9, 1)))


def test_a_member_cannot_ask_twice(db, alice, bob, group):
    _join(db, alice, group, bob)
    _leave(db, bob, group)

    with pytest.raises(ConflictError, match="already"):
        _leave(db, bob, group)


def test_an_invited_member_cannot_leave(db, alice, bob, group):
    sharing_service.invite_sharing_member(
        db, user_id=alice.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=bob.email),
        today=TODAY,
    )

    with pytest.raises(ConflictError, match="active"):
        _leave(db, bob, group)


def test_a_non_member_gets_a_404(db, alice, group):
    with pytest.raises(NotFoundError):
        _leave(db, make_user(db, "stranger@example.test"), group)


# --- Somebody must stay, and the creator hands the group over --------------------------------------------------


def test_the_last_member_cannot_leave(db, alice, group):
    with pytest.raises(ConflictError, match="stays"):
        _leave(db, alice, group)


def test_a_second_leave_cannot_empty_the_group(db, alice, bob, group):
    _join(db, alice, group, bob)
    _leave(db, bob, group)

    with pytest.raises(ConflictError, match="stays"):
        _leave(db, alice, group, successor=bob)


def test_the_creator_must_name_a_successor(db, alice, bob, group):
    _join(db, alice, group, bob)

    with pytest.raises(InvalidInputError, match="must name"):
        _leave(db, alice, group)

    assert _membership(db, group, alice).leaves_on is None


def test_the_creator_hands_the_group_over_when_asking_to_leave(db, alice, bob, group):
    _join(db, alice, group, bob)

    _leave(db, alice, group, successor=bob)

    assert _view(db, bob, group).created_by_public_id == bob.public_id


def test_only_the_creator_names_a_successor(db, alice, bob, group):
    _join(db, alice, group, bob)

    with pytest.raises(InvalidInputError, match="Only the creator"):
        _leave(db, bob, group, successor=alice)

    assert _view(db, alice, group).created_by_public_id == alice.public_id


def test_the_successor_must_be_a_member_of_the_group(db, alice, bob, group):
    _join(db, alice, group, bob)

    with pytest.raises(InvalidInputError, match="successor"):
        _leave(db, alice, group, successor=make_user(db, "stranger@example.test"))


# --- What keeps a member in the periods he leaves ---------------------------------------------------------------


def test_expenses_after_the_month_block_the_leave_and_are_named(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)
    after_the_month = _expense(db, bob, group, booked_on=date(2026, 10, 10))
    _expense(db, bob, group, booked_on=date(2026, 9, 12))  # inside the month: it does not block

    with pytest.raises(LeaveBlockedError) as raised:
        _leave(db, bob, group)

    assert raised.value.expense_public_ids == [after_the_month.public_id]
    assert raised.value.income_public_ids == []
    assert _membership(db, group, bob).leaves_on is None


def _joint_expense(db, payer, account, group, booked_on):
    [created] = create_transactions(db, payer.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("80"), currency="EUR", label="Rent", booked_on=booked_on,
        account_public_id=account.public_id, category_public_id=make_category(db).public_id,
        sharing_group_public_id=group.public_id,
    )], "en-US")
    return created


def test_expenses_of_a_joint_account_after_the_month_block_the_leave_of_a_holder(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)
    joint = make_account(db, alice, bob)
    paid_by_alice = _joint_expense(db, alice, joint, group, date(2026, 10, 10))

    with pytest.raises(LeaveBlockedError) as raised:
        _leave(db, bob, group)

    assert raised.value.expense_public_ids == [paid_by_alice.public_id]


def test_a_joint_account_is_not_shared_after_the_month_a_holder_leaves(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)
    joint = make_account(db, alice, bob)
    _leave(db, bob, group)

    _joint_expense(db, alice, joint, group, date(2026, 9, 20))  # inside his month: still shared
    with pytest.raises(ConflictError, match="leaves the group before the date"):
        _joint_expense(db, alice, joint, group, date(2026, 10, 10))


def test_unlinking_the_blocking_expenses_lets_the_member_leave(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)
    after_the_month = _expense(db, bob, group, booked_on=date(2026, 10, 10))
    with pytest.raises(LeaveBlockedError):
        _leave(db, bob, group)

    sharing_service.unlink_transactions_from_group(
        db, user_id=bob.id, group_public_id=group.public_id,
        payload=SharingTransactionsWrite(transaction_public_ids=[after_the_month.public_id]),
    )
    _leave(db, bob, group)

    assert _membership(db, group, bob).leaves_on == SEPTEMBER_END


def test_incomes_allocated_after_the_month_block_the_leave_and_are_named(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)
    october_income = _income(db, bob, date(2026, 10, 5))
    _allocate(db, bob, group, october_income)
    _allocate(db, bob, group, _income(db, bob, date(2026, 9, 20)))  # inside the month: it does not block

    with pytest.raises(LeaveBlockedError) as raised:
        _leave(db, bob, group)

    assert raised.value.expense_public_ids == []
    assert raised.value.income_public_ids == [october_income.public_id]

    sharing_service.delete_income_allocation(
        db, user_id=bob.id, group_public_id=group.public_id, transaction_public_id=october_income.public_id,
    )
    _leave(db, bob, group)


def test_a_leaving_member_allocates_no_income_after_the_month(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)
    _leave(db, bob, group)

    _allocate(db, bob, group, _income(db, bob, date(2026, 9, 20)))  # still the month of the leave
    with pytest.raises(ConflictError, match="leaving"):
        _allocate(db, bob, group, _income(db, bob, date(2026, 10, 5)))


# --- Cancelling -------------------------------------------------------------------------------------------------


def test_cancelling_puts_the_member_back_in_the_rules_that_follow(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)
    _leave(db, bob, group)

    _cancel_leave(db, bob, group)

    assert _membership(db, group, bob).leaves_on is None
    october = _period_starting(db, group, date(2026, 10, 1))
    assert _share_user_ids(db, group, october.terms) == {alice.id, bob.id}
    _expense(db, bob, group, booked_on=date(2026, 10, 10))  # no 409 any more


def test_cancelling_lifts_the_freeze_of_the_rules(db, alice, bob, group):
    _join(db, alice, group, bob)
    _leave(db, bob, group)

    _cancel_leave(db, bob, group)

    _propose_equal(db, alice, group, _period_starting(db, group, date(2026, 9, 1)))


def test_a_leave_cannot_be_cancelled_once_its_month_is_over(db, alice, bob, group):
    _join(db, alice, group, bob)
    _leave(db, bob, group)

    with pytest.raises(ConflictError, match="over"):
        _cancel_leave(db, bob, group, today=date(2026, 10, 1))


def test_there_is_nothing_to_cancel_without_a_leave(db, alice, bob, group):
    _join(db, alice, group, bob)

    with pytest.raises(ConflictError, match="not leaving"):
        _cancel_leave(db, bob, group)


# --- The closure turns the member to left -----------------------------------------------------------------------

def test_a_carry_waits_while_the_departing_member_still_owes(db, alice, bob, group):
    _join(db, alice, group, bob)
    _expense(db, alice, group)  # 100 paid by alice: bob owes 50
    _leave(db, bob, group)
    _close_september(db, alice, group, SharingRemainderPolicy.CARRY)

    view = _confirm(db, bob, group)  # everybody confirmed

    assert view.closure.status is not SharingClosureStatus.COMPLETED
    assert view.closure.unsettled_departure_user_public_ids == [bob.public_id]
    membership = _membership(db, group, bob)
    assert (membership.status, membership.leaves_on) == (SharingMemberStatus.ACTIVE, SEPTEMBER_END)


def test_a_closure_before_his_month_leaves_the_member_in_place(db, alice, bob, group):
    _add_next_period(db, alice, group)
    _join(db, alice, group, bob)
    _leave(db, bob, group, today=OCTOBER)  # leaves after October
    _close_september(db, alice, group, SharingRemainderPolicy.WAIVE)

    closure = _confirm_closure(db, bob, group)

    assert closure.status is SharingClosureStatus.COMPLETED
    membership = _membership(db, group, bob)
    assert (membership.status, membership.leaves_on) == (SharingMemberStatus.ACTIVE, date(2026, 10, 31))


def test_the_closure_of_his_month_turns_the_member_to_left(db, alice, bob, group):
    _join(db, alice, group, bob)
    _expense(db, alice, group)
    _leave(db, bob, group)
    _close_september(db, alice, group, SharingRemainderPolicy.WAIVE)

    closure = _confirm_closure(db, bob, group)

    assert closure.status is SharingClosureStatus.COMPLETED
    membership = _membership(db, group, bob)
    assert (membership.status, membership.left_at, membership.leaves_on) == (SharingMemberStatus.LEFT, OCTOBER_NOW,
                                                                             None)
    assert _membership(db, group, alice).status is SharingMemberStatus.ACTIVE
    with pytest.raises(NotFoundError):
        _view(db, bob, group)


def test_a_pending_proposal_is_judged_without_the_members_the_closure_let_go(db, alice, bob, group):
    _join(db, alice, group, bob)
    _add_next_period(db, alice, group)
    _leave(db, bob, group)
    _close_september(db, alice, group, SharingRemainderPolicy.WAIVE)
    # The freeze keeps the API from proposing while Bob leaves: written directly, rules for Alice alone, who stays.
    alice_member = _membership(db, group, alice)
    proposal = sharing_repo.add_sharing_terms(
        db, group_id=group.id, proposer_member_id=alice_member.id, split_mode=SharingSplitMode.EQUAL,
        zero_income_policy=SharingZeroIncomePolicy.REIMBURSE, effective_from=date(2026, 10, 1),
        target_period_id=_period_starting(db, group, date(2026, 10, 1)).id,
        shares=[SharingTermsShare(member_id=alice_member.id)], status=SharingTermsStatus.PENDING, decided_at=None,
    )

    _confirm_closure(db, bob, group)

    db.refresh(proposal)
    assert proposal.status is SharingTermsStatus.PENDING  # still covers every active member: Bob has left


def test_a_carry_completes_when_the_departing_member_owes_nothing(db, alice, bob, group):
    _join(db, alice, group, bob)
    _leave(db, bob, group)
    _close_september(db, alice, group, SharingRemainderPolicy.CARRY)
    assert _view(db, alice, group).closure.unsettled_departure_user_public_ids == []

    closure = _confirm_closure(db, bob, group)

    assert closure.status is SharingClosureStatus.COMPLETED
    assert _membership(db, group, bob).status is SharingMemberStatus.LEFT


def test_the_member_who_leaves_by_confirming_gets_no_group_back(db, alice, bob, group):
    _join(db, alice, group, bob)
    _leave(db, bob, group)
    _close_september(db, alice, group, SharingRemainderPolicy.WAIVE)

    assert _confirm(db, bob, group) is None  # the API answers 204


def test_the_other_members_still_get_the_group_back_when_the_closure_makes_somebody_leave(db, alice, bob, group):
    _join(db, alice, group, bob)
    _leave(db, bob, group)
    _close_september(db, bob, group, SharingRemainderPolicy.WAIVE)

    view = _confirm(db, alice, group)

    assert {member.user_public_id: member.status for member in view.members}[bob.public_id] is SharingMemberStatus.LEFT


def test_a_waiver_blocks_no_departure(db, alice, bob, group):
    _join(db, alice, group, bob)
    _expense(db, alice, group)  # bob owes 50
    _leave(db, bob, group)
    _close_september(db, alice, group, SharingRemainderPolicy.WAIVE)

    assert _view(db, alice, group).closure.unsettled_departure_user_public_ids == []


def test_nobody_blocks_a_closure_when_nobody_leaves(db, alice, bob, group):
    _join(db, alice, group, bob)
    _expense(db, alice, group)
    _close_september(db, alice, group, SharingRemainderPolicy.CARRY)

    assert _view(db, alice, group).closure.unsettled_departure_user_public_ids == []


def test_the_creditor_who_leaves_by_accepting_the_last_transfer_gets_no_group_back(db, alice, bob, group):
    _join(db, alice, group, bob)
    _expense(db, bob, group)  # 100 paid by bob: alice owes 50
    _leave(db, bob, group)
    transfer = SharingTransferWrite(
        to_user_public_id=bob.public_id, from_account_public_id=make_account(db, alice).public_id,
        amount=Decimal("50"), transferred_on=date(2026, 10, 1),
    )
    _close_september(db, alice, group, SharingRemainderPolicy.CARRY, transfers=[transfer])
    closure = _closure_of(db, group)

    out = closure_service.accept_transfer(
        db, user_id=bob.id, group_public_id=group.public_id, closure_public_id=closure.public_id,
        transfer_public_id=closure.settlements[0].public_id,
        payload=SharingTransferAcceptWrite(to_account_public_id=make_account(db, bob).public_id),
        today=OCTOBER, now=OCTOBER_NOW,
    )

    assert out is None  # the API answers 204
    assert closure.status is SharingClosureStatus.COMPLETED
    assert _membership(db, group, bob).status is SharingMemberStatus.LEFT
