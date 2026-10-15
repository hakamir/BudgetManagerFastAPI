from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.domain.errors import ConflictError, NotFoundError
from app.models import (
    SharingClosure, SharingClosureStatus, SharingGroup, SharingPeriod, SharingPeriodStatus,
    SharingSettlement, SharingSettlementStatus, SharingSplitMode, Transaction, TransactionKind,
)
from app.models.category import CategoryType
from app.schemas.sharing import (
    SharingClosureWrite, SharingIncomeAllocationWrite, SharingInvitationWrite, SharingInviteWrite,
    SharingTermsVoteWrite, SharingTermsWrite, SharingTransactionsWrite, SharingTransferAcceptWrite,
    SharingTransferWrite,
)
from app.schemas.transaction import TransactionEntryWrite
import app.repositories.sharing as sharing_repo
from app.services import sharing as sharing_service
from app.services import sharing_closures as closure_service
from app.services import transactions as transaction_service
from app.services.transactions import create_transactions
from tests.factories import make_account, make_category, make_user

TODAY = date(2026, 9, 15)
NOW = datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc)
OCTOBER = date(2026, 10, 5)  # September is over
NOVEMBER = date(2026, 11, 5)
CLOSING = datetime(2026, 10, 6, 9, 0, tzinfo=timezone.utc)
SEPTEMBER = date(2026, 9, 1)
OCT_1 = date(2026, 10, 1)
BANK_DAY = date(2026, 10, 1)
LOCALE = "en-US"


def _join(db, owner, group, guest):
    sharing_service.invite_sharing_member(
        db, user_id=owner.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=guest.email),
        today=TODAY,
    )
    sharing_service.respond_to_invitation(
        db, user_id=guest.id, group_public_id=group.public_id,
        payload=SharingInvitationWrite(response="accept"), now=NOW, today=TODAY,
    )


def _entry(account, category, group=None, *, amount="100", booked_on=date(2026, 9, 10), label="Groceries",
           kind=TransactionKind.EXPENSE):
    return TransactionEntryWrite(
        kind=kind, amount=Decimal(amount), currency="EUR", label=label, booked_on=booked_on,
        account_public_id=account.public_id, category_public_id=category.public_id,
        sharing_group_public_id=group.public_id if group else None,
    )


def _book(db, user, group=None, *, amount="100", booked_on=date(2026, 9, 10), kind=TransactionKind.EXPENSE):
    account = make_account(db, user)
    category = make_category(
        db, category_type=CategoryType.INCOME if kind is TransactionKind.INCOME else CategoryType.EXPENSE)
    [created] = create_transactions(
        db, user.id, [_entry(account, category, group, amount=amount, booked_on=booked_on, kind=kind)], LOCALE)
    return created, account, category


def _period(db, group, starts_on) -> SharingPeriod:
    return db.scalars(select(SharingPeriod).where(
        SharingPeriod.group_id == group.id, SharingPeriod.starts_on == starts_on)).one()


def _close(db, user, group, *starts_on, policy="carry", today=OCTOBER):
    return closure_service.create_closure(
        db, user_id=user.id, group_public_id=group.public_id, today=today, now=CLOSING,
        payload=SharingClosureWrite(
            period_public_ids=[_period(db, group, day).public_id for day in starts_on], remainder_policy=policy),
    )


def _view(db, user, group, today=OCTOBER):
    return sharing_service.get_sharing_group(db, user_id=user.id, public_id=group.public_id, today=today)


def _confirm(db, user, group, out, today=OCTOBER):
    return closure_service.confirm_closure(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        today=today, now=CLOSING,
    )


def _resume(db, user, group, out, today=OCTOBER):
    return closure_service.resume_closure(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        today=today, now=CLOSING,
    )


def _cancel(db, user, group, out, today=OCTOBER):
    return closure_service.cancel_closure(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        today=today, now=CLOSING,
    )


def _declare(db, user, group, out, to, account, amount="50"):
    return closure_service.declare_transfer(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        payload=SharingTransferWrite(
            to_user_public_id=to.public_id, from_account_public_id=account.public_id, amount=Decimal(amount),
            transferred_on=BANK_DAY),
        today=OCTOBER, now=CLOSING,
    )


def _accept(db, user, group, out, account, index=0):
    return closure_service.accept_transfer(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        transfer_public_id=out.closure.transfers[index].public_id,
        payload=SharingTransferAcceptWrite(to_account_public_id=account.public_id), today=OCTOBER, now=CLOSING,
    )


def _by_user(period_out):
    return {line.user_public_id: line for line in period_out.balances}


def _period_out(out, starts_on):
    return next(period for period in out.periods if period.starts_on == starts_on)


def _residuals(out):
    return {r.user_public_id: r.amount for r in out.closure.residuals}


@pytest.fixture
def clara(db):
    return make_user(db, "clara@example.test")


@pytest.fixture
def pair(db, group, alice, bob):
    """Alice paid 100 in September: Bob owes her 50. Alice started to close September."""
    _join(db, alice, group, bob)
    _book(db, alice, group)
    return _close(db, alice, group, SEPTEMBER)


def _assert_suspended(out):
    assert out.closure.status is SharingClosureStatus.SUSPENDED
    assert out.closure.confirmations == []


def test_an_expense_in_a_covered_period_suspends_the_closure(db, group, alice, bob, pair):
    assert [c.user_public_id for c in pair.closure.confirmations] == [alice.public_id]

    _book(db, bob, group, amount="30", booked_on=date(2026, 9, 12))

    out = _view(db, alice, group)
    _assert_suspended(out)
    assert _residuals(out) == {alice.public_id: Decimal("35"), bob.public_id: Decimal("-35")}  # 130 shared by two


def test_an_expense_in_a_later_period_does_not_touch_the_closure(db, group, alice, bob):
    _join(db, alice, group, bob)
    sharing_service.sync_sharing_periods(db, group_id=group.id, today=NOVEMBER)
    _book(db, alice, group)
    _close(db, alice, group, SEPTEMBER, today=NOVEMBER)

    _book(db, bob, group, amount="30", booked_on=date(2026, 10, 10))

    out = _view(db, alice, group, today=NOVEMBER)
    assert out.closure.status is SharingClosureStatus.PENDING
    assert len(out.closure.confirmations) == 1


def test_an_expense_older_than_every_open_period_lands_in_the_closure_and_suspends_it(db, group, alice, bob, pair):
    _book(db, bob, group, amount="30", booked_on=date(2026, 8, 20))  # before the first period: first open one

    _assert_suspended(_view(db, alice, group))


def test_editing_the_label_of_an_expense_leaves_the_closure_alone(db, group, alice, bob):
    _join(db, alice, group, bob)
    created, account, category = _book(db, alice, group)
    _close(db, alice, group, SEPTEMBER)

    transaction_service.update_transaction(
        db, alice.id, created.public_id, _entry(account, category, group, label="Supermarket"), LOCALE)

    assert _view(db, alice, group).closure.status is SharingClosureStatus.PENDING


def test_changing_the_amount_of_an_expense_suspends_the_closure(db, group, alice, bob):
    _join(db, alice, group, bob)
    created, account, category = _book(db, alice, group)
    _close(db, alice, group, SEPTEMBER)

    transaction_service.update_transaction(
        db, alice.id, created.public_id, _entry(account, category, group, amount="120"), LOCALE)

    _assert_suspended(_view(db, alice, group))


def test_moving_an_expense_out_of_the_covered_period_suspends_the_closure(db, group, alice, bob):
    _join(db, alice, group, bob)
    sharing_service.sync_sharing_periods(db, group_id=group.id, today=NOVEMBER)
    created, account, category = _book(db, alice, group)
    _close(db, alice, group, SEPTEMBER, today=NOVEMBER)

    transaction_service.update_transaction(
        db, alice.id, created.public_id, _entry(account, category, group, booked_on=date(2026, 10, 10)), LOCALE)

    _assert_suspended(_view(db, alice, group, today=NOVEMBER))


def test_moving_an_expense_into_the_covered_period_suspends_the_closure(db, group, alice, bob):
    _join(db, alice, group, bob)
    sharing_service.sync_sharing_periods(db, group_id=group.id, today=NOVEMBER)
    _book(db, alice, group)
    created, account, category = _book(db, alice, group, amount="20", booked_on=date(2026, 10, 10))
    _close(db, alice, group, SEPTEMBER, today=NOVEMBER)
    assert _view(db, alice, group, today=NOVEMBER).closure.status is SharingClosureStatus.PENDING

    transaction_service.update_transaction(
        db, alice.id, created.public_id, _entry(account, category, group, amount="20"), LOCALE)  # back in September

    _assert_suspended(_view(db, alice, group, today=NOVEMBER))


def test_only_a_pending_closure_is_suspended(db, group, alice, bob):
    _join(db, alice, group, bob)
    _book(db, alice, group)
    out = _confirm(db, bob, group, _close(db, alice, group, SEPTEMBER))
    september = _period(db, group, SEPTEMBER)
    assert out.closure is None  # completed

    assert sharing_repo.suspend_pending_closure(db, group.id, [september.id]) is False

    closure = db.scalars(select(SharingClosure).where(SharingClosure.group_id == group.id)).one()
    assert closure.status is SharingClosureStatus.COMPLETED


def test_deleting_an_expense_suspends_the_closure(db, group, alice, bob):
    _join(db, alice, group, bob)
    created, _, _ = _book(db, alice, group)
    _close(db, alice, group, SEPTEMBER)

    transaction_service.delete_transaction(db, alice.id, created.public_id)

    _assert_suspended(_view(db, alice, group))


def test_linking_an_expense_to_the_group_suspends_the_closure(db, group, alice, bob):
    _join(db, alice, group, bob)
    created, _, _ = _book(db, alice)  # not shared yet
    _close(db, alice, group, SEPTEMBER)

    sharing_service.link_transactions_to_group(
        db, user_id=alice.id, group_public_id=group.public_id,
        payload=SharingTransactionsWrite(transaction_public_ids=[created.public_id]), today=OCTOBER)

    _assert_suspended(_view(db, alice, group))


def test_unlinking_an_expense_from_the_group_suspends_the_closure(db, group, alice, bob):
    _join(db, alice, group, bob)
    created, _, _ = _book(db, alice, group)
    _close(db, alice, group, SEPTEMBER)

    sharing_service.unlink_transactions_from_group(
        db, user_id=alice.id, group_public_id=group.public_id,
        payload=SharingTransactionsWrite(transaction_public_ids=[created.public_id]))

    _assert_suspended(_view(db, alice, group))


def test_allocating_an_income_suspends_the_closure_but_the_same_allocation_again_does_not(db, group, alice, bob):
    _join(db, alice, group, bob)
    income, _, _ = _book(db, alice, kind=TransactionKind.INCOME, amount="2000")
    _close(db, alice, group, SEPTEMBER)

    def allocate(amount):
        return sharing_service.update_income_allocation(
            db, user_id=alice.id, group_public_id=group.public_id, transaction_public_id=income.public_id,
            payload=SharingIncomeAllocationWrite(amount=Decimal(amount)))

    allocate("1500")
    _assert_suspended(_view(db, alice, group))

    _resume(db, bob, group, _view(db, alice, group))
    allocate("1500")  # nothing changed
    assert _view(db, alice, group).closure.status is SharingClosureStatus.PENDING

    allocate("1000")
    _assert_suspended(_view(db, alice, group))


def test_removing_an_income_allocation_suspends_the_closure(db, group, alice, bob):
    _join(db, alice, group, bob)
    income, _, _ = _book(db, alice, kind=TransactionKind.INCOME, amount="2000")
    sharing_service.update_income_allocation(
        db, user_id=alice.id, group_public_id=group.public_id, transaction_public_id=income.public_id,
        payload=SharingIncomeAllocationWrite(amount=Decimal("1500")))
    _close(db, alice, group, SEPTEMBER)

    sharing_service.delete_income_allocation(
        db, user_id=alice.id, group_public_id=group.public_id, transaction_public_id=income.public_id)

    _assert_suspended(_view(db, alice, group))


def test_rules_accepted_for_a_covered_period_suspend_the_closure(db, group, alice, bob, pair):
    proposed = sharing_service.propose_sharing_terms(
        db=db, user_id=alice.id, group_public_id=group.public_id, today=OCTOBER, now=NOW,
        payload=SharingTermsWrite(
            split_mode=SharingSplitMode.EQUAL, target_period_public_id=_period(db, group, SEPTEMBER).public_id),
    )
    assert _view(db, alice, group).closure.status is SharingClosureStatus.PENDING  # a proposal moves nothing

    sharing_service.vote_on_sharing_terms(
        db=db, user_id=bob.id, group_public_id=group.public_id, terms_public_id=proposed.pending_terms.public_id,
        payload=SharingTermsVoteWrite(approved=True), today=OCTOBER, now=NOW)

    _assert_suspended(_view(db, alice, group))


def test_a_suspended_closure_waits_to_be_resumed(db, group, alice, bob, pair):
    _book(db, bob, group, amount="30", booked_on=date(2026, 9, 12))
    suspended = _view(db, alice, group)

    with pytest.raises(ConflictError, match="resume it first"):
        _confirm(db, bob, group, suspended)
    with pytest.raises(ConflictError, match="resume it first"):
        _declare(db, bob, group, suspended, alice, make_account(db, bob))


def test_only_a_suspended_closure_is_resumed(db, group, alice, bob, pair):
    with pytest.raises(ConflictError, match="Only a suspended closure"):
        _resume(db, bob, group, pair)  # still pending


def test_resuming_puts_the_closure_back_without_any_confirmation(db, group, alice, bob, pair):
    _book(db, bob, group, amount="30", booked_on=date(2026, 9, 12))

    resumed = _resume(db, bob, group, _view(db, alice, group))

    assert resumed.closure.status is SharingClosureStatus.PENDING
    assert resumed.closure.confirmations == []  # resuming is not confirming
    assert _residuals(resumed) == {alice.public_id: Decimal("35"), bob.public_id: Decimal("-35")}


def test_a_resumed_closure_completes_on_the_new_balances(db, group, alice, bob, pair):
    _book(db, bob, group, amount="30", booked_on=date(2026, 9, 12))
    resumed = _resume(db, bob, group, _view(db, alice, group))
    resumed = _confirm(db, alice, group, resumed)

    done = _confirm(db, bob, group, resumed)

    assert done.closure is None
    september = _by_user(_period_out(done, SEPTEMBER))
    assert (september[alice.public_id].paid_amount, september[bob.public_id].paid_amount) == (
        Decimal("100"), Decimal("30"))
    assert (september[alice.public_id].carried_out_amount, september[bob.public_id].carried_out_amount) == (
        Decimal("35"), Decimal("-35"))


def test_only_an_active_member_resumes(db, group, alice, bob, clara, pair):
    _book(db, bob, group, amount="30", booked_on=date(2026, 9, 12))
    suspended = _view(db, alice, group)
    sharing_service.invite_sharing_member(
        db, user_id=alice.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=clara.email),
        today=OCTOBER)

    with pytest.raises(ConflictError):
        _resume(db, clara, group, suspended)  # invited, not active yet
    outsider = make_user(db, "outsider@example.test")
    with pytest.raises(NotFoundError):
        _resume(db, outsider, group, suspended)


def test_a_suspended_closure_can_be_cancelled(db, group, alice, bob, pair):
    _book(db, bob, group, amount="30", booked_on=date(2026, 9, 12))

    cancelled = _cancel(db, bob, group, _view(db, alice, group))

    assert cancelled.closure is None
    assert _period_out(cancelled, SEPTEMBER).closure_public_id is None


def test_an_accepted_transfer_survives_the_suspension_and_stays_locked(db, group, alice, bob, clara):
    _join(db, alice, group, bob)
    _join(db, alice, group, clara)
    _book(db, alice, group, amount="90")
    alice_account, bob_account = make_account(db, alice), make_account(db, bob)
    out = _close(db, alice, group, SEPTEMBER)
    out = _declare(db, bob, group, out, alice, bob_account, "30")
    out = _accept(db, alice, group, out, alice_account)
    transaction_id = out.closure.transfers[0].transaction_public_id

    _book(db, clara, group, amount="30", booked_on=date(2026, 9, 12))

    suspended = _view(db, alice, group)
    _assert_suspended(suspended)
    assert suspended.closure.transfers[0].status is SharingSettlementStatus.AWAITING_CONFIRMATION
    with pytest.raises(ConflictError, match="settles a sharing group"):
        transaction_service.delete_transaction(db, alice.id, transaction_id)


@pytest.fixture
def dora(db):
    return make_user(db, "dora@example.test")


def _trio_with_an_accepted_transfer(db, group, alice, bob, clara):
    """Alice paid 90, Bob and Clara owe 30 each: Bob's transfer is accepted, Clara did not do anything yet."""
    _join(db, alice, group, bob)
    _join(db, alice, group, clara)
    _book(db, alice, group, amount="90")
    out = _close(db, alice, group, SEPTEMBER)
    out = _declare(db, bob, group, out, alice, make_account(db, bob), "30")
    out = _accept(db, alice, group, out, make_account(db, alice))
    assert out.closure.status is SharingClosureStatus.PENDING
    return out


def test_a_new_member_cancels_a_pending_closure_and_its_transfers(db, group, alice, bob, clara, dora):
    sharing_service.invite_sharing_member(
        db, user_id=alice.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=dora.email),
        today=TODAY)
    out = _trio_with_an_accepted_transfer(db, group, alice, bob, clara)
    transaction_id = out.closure.transfers[0].transaction_public_id

    sharing_service.respond_to_invitation(
        db, user_id=dora.id, group_public_id=group.public_id, payload=SharingInvitationWrite(response="accept"),
        now=CLOSING, today=OCTOBER)

    out = _view(db, alice, group)
    assert out.closure is None
    assert _period_out(out, SEPTEMBER).status is SharingPeriodStatus.OPEN
    assert _period_out(out, SEPTEMBER).closure_public_id is None
    [history] = closure_service.list_closures(db, user_id=alice.id, group_public_id=group.public_id, today=OCTOBER)
    assert history.status is SharingClosureStatus.CANCELLED
    assert [t.status for t in history.transfers] == [SharingSettlementStatus.CANCELLED]
    transaction_service.delete_transaction(db, alice.id, transaction_id)  # the transfer is an ordinary transaction


def test_declining_an_invitation_leaves_the_closure_alone(db, group, alice, bob, clara):
    _join(db, alice, group, bob)
    _book(db, alice, group)
    sharing_service.invite_sharing_member(
        db, user_id=alice.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=clara.email),
        today=TODAY)
    _close(db, alice, group, SEPTEMBER)

    sharing_service.respond_to_invitation(
        db, user_id=clara.id, group_public_id=group.public_id, payload=SharingInvitationWrite(response="decline"),
        now=CLOSING, today=OCTOBER)

    assert _view(db, alice, group).closure.status is SharingClosureStatus.PENDING


def test_deleting_a_group_takes_its_closure_in_progress_with_it(db, group, alice, bob, clara):
    out = _trio_with_an_accepted_transfer(db, group, alice, bob, clara)
    transaction_id = out.closure.transfers[0].transaction_public_id
    group_id = group.id

    sharing_service.delete_sharing_group(db, user_id=alice.id, public_id=group.public_id)

    assert db.scalars(select(SharingClosure).where(SharingClosure.group_id == group_id)).all() == []
    assert db.scalars(select(SharingSettlement)).all() == []
    assert db.scalars(select(SharingGroup).where(SharingGroup.id == group_id)).all() == []
    kept = db.scalars(select(Transaction).where(Transaction.public_id == transaction_id)).one()
    assert kept.kind is TransactionKind.TRANSFER  # a real transfer: it stays in the accounts
    transaction_service.delete_transaction(db, alice.id, transaction_id)  # and is an ordinary transaction again
