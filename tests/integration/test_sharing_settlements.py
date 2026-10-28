from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.domain.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import (
    SharingClosure, SharingClosureStatus, SharingPeriod, SharingPeriodStatus, SharingSettlementStatus,
    TransactionKind,
)
from app.schemas.sharing import (
    SharingClosureWrite, SharingInvitationWrite, SharingInviteWrite, SharingTransferAcceptWrite, SharingTransferWrite,
)
from app.schemas.transaction import TransactionEntryWrite, TransactionTransferWrite
from app.services import sharing as sharing_service
from app.services import sharing_closures as closure_service
from app.services import transactions as transaction_service
from app.services.transactions import create_transactions
from tests.factories import make_account, make_category, make_user
from tests.sharing_views import current_period_of

TODAY = date(2026, 9, 15)
NOW = datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc)
OCTOBER = date(2026, 10, 5)  # September is over
NOVEMBER = date(2026, 11, 5)  # September and October are over
CLOSING = datetime(2026, 10, 6, 9, 0, tzinfo=timezone.utc)
SEPTEMBER = date(2026, 9, 1)
OCT_1 = date(2026, 10, 1)
NOV_1 = date(2026, 11, 1)
BANK_DAY = date(2026, 10, 1)  # the date of the transfer on the members' bank accounts


def _join(db, owner, group, guest):
    sharing_service.invite_sharing_member(
        db, user_id=owner.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=guest.email),
        today=TODAY,
    )
    sharing_service.respond_to_invitation(
        db, user_id=guest.id, group_public_id=group.public_id,
        payload=SharingInvitationWrite(response="accept"), now=NOW, today=TODAY,
    )


def _expense(db, user, group, amount="100", booked_on=date(2026, 9, 10)):
    [created] = create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal(amount), currency="EUR", label="Groceries",
        booked_on=booked_on, account_public_id=make_account(db, user).public_id,
        category_public_id=make_category(db).public_id, sharing_group_public_id=group.public_id,
    )], "en-US")
    return created


def _period(db, group, starts_on) -> SharingPeriod:
    return db.scalars(select(SharingPeriod).where(
        SharingPeriod.group_id == group.id, SharingPeriod.starts_on == starts_on)).one()


def _transfer(to, account, amount="50", on=BANK_DAY):
    return SharingTransferWrite(
        to_user_public_id=to.public_id, from_account_public_id=account.public_id, amount=Decimal(amount),
        transferred_on=on,
    )


def _close(db, user, group, *starts_on, policy="carry", transfers=(), today=OCTOBER):
    return closure_service.create_closure(
        db, user_id=user.id, group_public_id=group.public_id, today=today, now=CLOSING,
        payload=SharingClosureWrite(
            period_public_ids=[_period(db, group, day).public_id for day in starts_on],
            remainder_policy=policy, transfers=list(transfers)),
    )


def _declare(db, user, group, out, transfer, today=OCTOBER):
    return closure_service.declare_transfer(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        payload=transfer, today=today, now=CLOSING,
    )


def _accept(db, user, group, out, account, index=0, today=OCTOBER):
    return closure_service.accept_transfer(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        transfer_public_id=out.closure.transfers[index].public_id,
        payload=SharingTransferAcceptWrite(to_account_public_id=account.public_id), today=today, now=CLOSING,
    )


def _withdraw(db, user, group, out, index=0, today=OCTOBER):
    return closure_service.withdraw_transfer(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        transfer_public_id=out.closure.transfers[index].public_id, today=today, now=CLOSING,
    )


def _confirm(db, user, group, out, today=OCTOBER):
    return closure_service.confirm_closure(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        today=today, now=CLOSING,
    )


def _cancel(db, user, group, out, today=OCTOBER):
    return closure_service.cancel_closure(
        db, user_id=user.id, group_public_id=group.public_id, closure_public_id=out.closure.public_id,
        today=today, now=CLOSING,
    )


def _by_user(period_out):
    return {line.user_public_id: line for line in period_out.balances}


def _period_out(out, starts_on):
    return next(period for period in out.periods if period.starts_on == starts_on)


def _any_transfer_payload():
    return TransactionTransferWrite(
        kind=TransactionKind.TRANSFER, currency="EUR", amount=Decimal("1"), label="x", booked_on=OCTOBER,
        from_account_public_id=uuid4(), to_account_public_id=uuid4(),
    )


@pytest.fixture
def clara(db):
    return make_user(db, "clara@example.test")


@pytest.fixture
def pair(db, group, alice, bob):
    """Alice paid 100 in September: Bob owes her 50."""
    _join(db, alice, group, bob)
    _expense(db, alice, group)
    return make_account(db, alice), make_account(db, bob)


@pytest.fixture
def trio(db, group, alice, bob, clara):
    """Alice paid 90 in September: Bob and Clara owe her 30 each."""
    _join(db, alice, group, bob)
    _join(db, alice, group, clara)
    _expense(db, alice, group, amount="90")
    return make_account(db, alice), make_account(db, bob), make_account(db, clara)


def test_a_declared_transfer_accepted_by_the_creditor_settles_the_period(db, group, alice, bob, pair):
    alice_account, bob_account = pair

    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account)])

    closure = out.closure
    assert closure.status is SharingClosureStatus.PENDING
    assert [c.user_public_id for c in closure.confirmations] == [bob.public_id]
    [transfer] = closure.transfers
    assert (transfer.status, transfer.amount, transfer.suggested_amount, transfer.transferred_on) == (
        SharingSettlementStatus.REQUESTED, Decimal("50"), Decimal("50"), BANK_DAY)
    assert transfer.from_account.public_id == bob_account.public_id  # Bob sees where he sent it from
    assert (transfer.to_account, transfer.transaction_public_id) == (None, None)
    assert closure.residuals == []  # nothing is left to carry once the transfer counts

    done = _accept(db, alice, group, out, alice_account)

    assert done.closure is None
    september = _by_user(_period_out(done, SEPTEMBER))
    assert (september[alice.public_id].settled_amount, september[bob.public_id].settled_amount) == (
        Decimal("50"), Decimal("-50"))
    assert (september[alice.public_id].carried_out_amount, september[bob.public_id].carried_out_amount) == (
        Decimal("0"), Decimal("0"))
    assert _period_out(done, SEPTEMBER).status is SharingPeriodStatus.CLOSED


def test_the_accepted_transfer_is_recorded_in_both_accounts_and_each_member_sees_only_his_own(
        db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account)])
    _accept(db, alice, group, out, alice_account)

    [history] = closure_service.list_closures(db, user_id=alice.id, group_public_id=group.public_id, today=OCTOBER)
    [settled] = history.transfers
    as_creditor = transaction_service.get_transaction(db, alice.id, settled.transaction_public_id, "en-US")
    as_debtor = transaction_service.get_transaction(db, bob.id, settled.transaction_public_id, "en-US")

    assert (as_creditor.kind, as_creditor.amount, as_creditor.booked_on, as_creditor.currency) == (
        TransactionKind.TRANSFER, Decimal("50"), BANK_DAY, "EUR")
    assert as_creditor.label == f"Settlement – {group.name}"
    assert as_creditor.description == "Periods 2026-09"
    assert as_creditor.sharing_settlement_public_id == settled.public_id
    assert as_creditor.account is None  # the source belongs to Bob
    assert as_creditor.counterparty_account.public_id == alice_account.public_id
    assert as_debtor.account.public_id == bob_account.public_id
    assert as_debtor.counterparty_account is None  # the destination belongs to Alice
    assert (settled.status, settled.confirmed_at) == (SharingSettlementStatus.CONFIRMED, CLOSING)
    assert settled.to_account.public_id == alice_account.public_id and settled.from_account is None


def test_a_partial_transfer_carries_the_rest_to_the_next_period(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account, "30")])
    assert out.closure.transfers[0].suggested_amount == Decimal("50")
    assert {r.user_public_id: r.amount for r in out.closure.residuals} == {
        alice.public_id: Decimal("20"), bob.public_id: Decimal("-20")}

    done = _accept(db, alice, group, out, alice_account)

    september = _by_user(_period_out(done, SEPTEMBER))
    assert (september[bob.public_id].settled_amount, september[bob.public_id].carried_out_amount) == (
        Decimal("-30"), Decimal("-20"))
    assert _by_user(current_period_of(done))[bob.public_id].carried_in_amount == Decimal("-20")


def test_a_partial_transfer_can_be_waived(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, policy="waive", transfers=[_transfer(alice, bob_account, "30")])

    done = _accept(db, alice, group, out, alice_account)

    september = _by_user(_period_out(done, SEPTEMBER))
    assert (september[bob.public_id].carried_out_amount, september[bob.public_id].waived_amount) == (
        Decimal("0"), Decimal("-20"))
    assert all(line.carried_in_amount == 0 for line in current_period_of(done).balances)


def test_an_overpayment_is_accepted_and_carried_as_a_positive_balance(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account, "60")])

    done = _accept(db, alice, group, out, alice_account)

    september = _by_user(_period_out(done, SEPTEMBER))
    assert (september[bob.public_id].carried_out_amount, september[alice.public_id].carried_out_amount) == (
        Decimal("10"), Decimal("-10"))
    assert _by_user(current_period_of(done))[bob.public_id].carried_in_amount == Decimal("10")


def test_an_overpayment_can_be_waived(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, policy="waive", transfers=[_transfer(alice, bob_account, "60")])

    done = _accept(db, alice, group, out, alice_account)

    september = _by_user(_period_out(done, SEPTEMBER))
    assert (september[bob.public_id].carried_out_amount, september[bob.public_id].waived_amount) == (
        Decimal("0"), Decimal("10"))


def test_one_transfer_covers_every_period_of_the_closure(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    _expense(db, alice, group, amount="240", booked_on=date(2026, 10, 10))  # Bob owes 120 more in October
    sharing_service.sync_sharing_periods(db, group_id=group.id, today=NOVEMBER)

    out = _close(db, bob, group, SEPTEMBER, OCT_1, today=NOVEMBER,
                 transfers=[_transfer(alice, bob_account, "170", date(2026, 11, 2))])
    done = _accept(db, alice, group, out, alice_account, today=NOVEMBER)

    september = _by_user(_period_out(done, SEPTEMBER))
    october = _by_user(_period_out(done, OCT_1))
    assert september[bob.public_id].settled_amount == Decimal("0")  # the transfer belongs to the last period
    assert (october[bob.public_id].carried_in_amount, october[bob.public_id].settled_amount) == (
        Decimal("-50"), Decimal("-170"))
    assert october[bob.public_id].carried_out_amount == Decimal("0")
    [history] = closure_service.list_closures(db, user_id=bob.id, group_public_id=group.public_id, today=NOVEMBER)
    assert history.period_public_ids == [_period(db, group, SEPTEMBER).public_id, _period(db, group, OCT_1).public_id]
    transaction = transaction_service.get_transaction(db, bob.id, history.transfers[0].transaction_public_id, "en-US")
    assert transaction.description == "Periods 2026-09, 2026-10"
    assert transaction.booked_on == date(2026, 11, 2)


def test_only_a_debtor_declares_a_transfer(db, group, alice, bob, pair):
    alice_account, _ = pair
    out = _close(db, alice, group, SEPTEMBER)

    with pytest.raises(ConflictError, match="owes something"):
        _declare(db, alice, group, out, _transfer(bob, alice_account))


def test_a_transfer_goes_to_a_member_who_is_owed(db, group, alice, bob, pair):
    _, bob_account = pair
    out = _close(db, alice, group, SEPTEMBER)

    with pytest.raises(ConflictError, match="is owed something"):
        _declare(db, bob, group, out, _transfer(bob, bob_account))  # to himself


def test_a_transfer_to_someone_outside_the_group_is_not_found(db, group, alice, bob, clara, pair):
    _, bob_account = pair
    out = _close(db, alice, group, SEPTEMBER)

    with pytest.raises(NotFoundError):
        _declare(db, bob, group, out, _transfer(clara, bob_account))


def test_a_transfer_is_declared_from_an_account_of_the_debtor(db, group, alice, bob, pair):
    alice_account, _ = pair
    out = _close(db, alice, group, SEPTEMBER)

    with pytest.raises(NotFoundError):
        _declare(db, bob, group, out, _transfer(alice, alice_account))  # Bob cannot use Alice's account


def test_a_transfer_cannot_be_dated_in_the_future(db, group, alice, bob, pair):
    _, bob_account = pair
    out = _close(db, alice, group, SEPTEMBER)

    with pytest.raises(InvalidInputError):
        _declare(db, bob, group, out, _transfer(alice, bob_account, on=date(2026, 10, 6)))


def test_the_receiver_picks_one_of_his_own_accounts(db, group, alice, bob, pair):
    _, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account)])

    with pytest.raises(NotFoundError):
        _accept(db, alice, group, out, bob_account)  # an account Alice does not hold


def test_a_transfer_goes_from_one_account_to_another(db, group, alice, bob):
    _join(db, alice, group, bob)
    _expense(db, alice, group)
    joint = make_account(db, alice, bob)
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, joint)])

    with pytest.raises(ConflictError, match="one account to another"):
        _accept(db, alice, group, out, joint)


def test_only_the_receiver_accepts_a_transfer(db, group, alice, bob, pair):
    _, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account)])

    with pytest.raises(ConflictError, match="receives a transfer"):
        _accept(db, bob, group, out, bob_account)


def test_a_transfer_is_accepted_once(db, group, alice, bob, clara, trio):
    alice_account, bob_account, clara_account = trio
    out = _close(db, alice, group, SEPTEMBER)
    out = _declare(db, bob, group, out, _transfer(alice, bob_account, "30"))
    out = _accept(db, alice, group, out, alice_account)

    with pytest.raises(ConflictError, match="already accepted"):
        _accept(db, alice, group, out, alice_account)


def test_declaring_a_transfer_clears_the_other_confirmations(db, group, alice, bob, pair):
    _, bob_account = pair
    out = _close(db, alice, group, SEPTEMBER)
    assert [c.user_public_id for c in out.closure.confirmations] == [alice.public_id]

    out = _declare(db, bob, group, out, _transfer(alice, bob_account))

    assert [c.user_public_id for c in out.closure.confirmations] == [bob.public_id]
    assert out.closure.status is SharingClosureStatus.PENDING


def test_a_transfer_is_withdrawn_by_its_debtor_until_it_is_accepted(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account)])

    with pytest.raises(ConflictError, match="declared a transfer"):
        _withdraw(db, alice, group, out)

    withdrawn = _withdraw(db, bob, group, out)

    assert (withdrawn.closure.transfers, withdrawn.closure.confirmations) == ([], [])
    assert {r.user_public_id: r.amount for r in withdrawn.closure.residuals} == {
        alice.public_id: Decimal("50"), bob.public_id: Decimal("-50")}


def test_an_accepted_transfer_cannot_be_withdrawn(db, group, alice, bob, clara, trio):
    alice_account, bob_account, _ = trio
    out = _close(db, alice, group, SEPTEMBER)
    out = _declare(db, bob, group, out, _transfer(alice, bob_account, "30"))
    out = _accept(db, alice, group, out, alice_account)

    with pytest.raises(ConflictError, match="already accepted"):
        _withdraw(db, bob, group, out)


def test_a_debtor_who_overpaid_declares_no_more(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account, "60")])

    with pytest.raises(ConflictError, match="owes something"):
        _declare(db, bob, group, out, _transfer(alice, bob_account, "5"))


def test_several_transfers_of_the_same_pair_add_up(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[
        _transfer(alice, bob_account, "30"), _transfer(alice, bob_account, "20")])
    assert out.closure.residuals == []

    out = _accept(db, alice, group, out, alice_account, index=0)
    done = _accept(db, alice, group, out, alice_account, index=1)

    assert _by_user(_period_out(done, SEPTEMBER))[bob.public_id].settled_amount == Decimal("-50")


def test_every_debtor_declares_his_own_transfer_and_the_closure_waits_for_everybody(db, group, alice, bob, clara, trio):
    alice_account, bob_account, clara_account = trio
    out = _close(db, alice, group, SEPTEMBER)
    assert {r.user_public_id: r.amount for r in out.closure.residuals} == {
        alice.public_id: Decimal("60"), bob.public_id: Decimal("-30"), clara.public_id: Decimal("-30")}

    out = _declare(db, bob, group, out, _transfer(alice, bob_account, "30"))
    assert {r.user_public_id: r.amount for r in out.closure.residuals} == {
        alice.public_id: Decimal("30"), clara.public_id: Decimal("-30")}
    [suggested] = out.closure.suggested_transfers
    assert (suggested.from_user_public_id, suggested.to_user_public_id) == (clara.public_id, alice.public_id)

    out = _declare(db, clara, group, out, _transfer(alice, clara_account, "30"))
    out = _accept(db, alice, group, out, alice_account, index=0)
    out = _accept(db, alice, group, out, alice_account, index=1)
    assert out.closure.status is SharingClosureStatus.PENDING  # Bob did not confirm since Clara declared hers

    done = _confirm(db, bob, group, out)

    assert done.closure is None
    september = _by_user(_period_out(done, SEPTEMBER))
    assert (september[alice.public_id].settled_amount, september[bob.public_id].settled_amount,
            september[clara.public_id].settled_amount) == (Decimal("60"), Decimal("-30"), Decimal("-30"))
    assert all(line.carried_out_amount == 0 for line in september.values())


def test_a_closure_waits_for_the_receiving_account_even_if_everybody_confirmed(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account)])

    out = _confirm(db, alice, group, out)

    assert out.closure.status is SharingClosureStatus.PENDING
    assert out.closure.transfers[0].status is SharingSettlementStatus.REQUESTED


def test_the_transfer_of_a_pending_closure_is_locked(db, group, alice, bob, clara, trio):
    alice_account, bob_account, _ = trio
    out = _close(db, alice, group, SEPTEMBER)
    out = _declare(db, bob, group, out, _transfer(alice, bob_account, "30"))
    out = _accept(db, alice, group, out, alice_account)
    transaction_id = out.closure.transfers[0].transaction_public_id

    with pytest.raises(ConflictError, match="settles a sharing group"):
        transaction_service.update_transaction(db, alice.id, transaction_id, _any_transfer_payload(), "en-US")
    with pytest.raises(ConflictError, match="settles a sharing group"):
        transaction_service.delete_transaction(db, bob.id, transaction_id)


def test_the_transfer_stays_locked_once_the_closure_is_completed(db, group, alice, bob, pair):
    alice_account, bob_account = pair
    out = _close(db, bob, group, SEPTEMBER, transfers=[_transfer(alice, bob_account)])
    [transfer] = out.closure.transfers
    _accept(db, alice, group, out, alice_account)
    [history] = closure_service.list_closures(db, user_id=bob.id, group_public_id=group.public_id, today=OCTOBER)

    with pytest.raises(ConflictError, match="settles a sharing group"):
        transaction_service.delete_transaction(db, alice.id, history.transfers[0].transaction_public_id)
    assert transfer.public_id == history.transfers[0].public_id


def test_cancelling_keeps_an_accepted_transfer_as_an_ordinary_transaction(db, group, alice, bob, clara, trio):
    alice_account, bob_account, _ = trio
    out = _close(db, alice, group, SEPTEMBER)
    out = _declare(db, bob, group, out, _transfer(alice, bob_account, "30"))
    out = _declare(db, clara, group, out, _transfer(alice, trio[2], "30"))
    out = _accept(db, alice, group, out, alice_account, index=0)
    transaction_id = out.closure.transfers[0].transaction_public_id

    cancelled = _cancel(db, clara, group, out)

    assert cancelled.closure is None
    [history] = closure_service.list_closures(db, user_id=alice.id, group_public_id=group.public_id, today=OCTOBER)
    assert [t.status for t in history.transfers] == [SharingSettlementStatus.CANCELLED] * 2
    assert history.transfers[0].transaction_public_id == transaction_id  # the link stays, for the record
    ordinary = transaction_service.get_transaction(db, alice.id, transaction_id, "en-US")
    assert ordinary.sharing_settlement_public_id is None
    # Still between two members' accounts: each one keeps seeing his own account only.
    assert (ordinary.account, ordinary.counterparty_account.public_id) == (None, alice_account.public_id)
    as_debtor = transaction_service.get_transaction(db, bob.id, transaction_id, "en-US")
    assert (as_debtor.account.public_id, as_debtor.counterparty_account) == (bob_account.public_id, None)
    transaction_service.delete_transaction(db, alice.id, transaction_id)  # not locked anymore
    assert _period_out(cancelled, SEPTEMBER).status is SharingPeriodStatus.OPEN


def test_a_transfer_left_by_a_deleted_group_still_hides_the_other_members_account(
        db, group, alice, bob, clara, trio):
    alice_account, bob_account, _ = trio
    out = _close(db, alice, group, SEPTEMBER)
    out = _declare(db, bob, group, out, _transfer(alice, bob_account, "30"))
    out = _accept(db, alice, group, out, alice_account)
    transaction_id = out.closure.transfers[0].transaction_public_id

    sharing_service.delete_sharing_group(db, user_id=alice.id, public_id=group.public_id)

    as_creditor = transaction_service.get_transaction(db, alice.id, transaction_id, "en-US")
    as_debtor = transaction_service.get_transaction(db, bob.id, transaction_id, "en-US")
    assert (as_creditor.account, as_creditor.counterparty_account.public_id) == (None, alice_account.public_id)
    assert (as_debtor.account.public_id, as_debtor.counterparty_account) == (bob_account.public_id, None)


def test_a_bad_transfer_creates_no_closure(db, group, alice, bob, pair):
    alice_account, _ = pair

    with pytest.raises(ConflictError):
        _close(db, alice, group, SEPTEMBER, transfers=[_transfer(bob, alice_account)])  # Alice is the creditor
    db.rollback()

    assert db.scalars(select(SharingClosure)).all() == []


def test_each_member_sees_only_his_own_account_of_a_transfer(db, group, alice, bob, clara, trio):
    alice_account, bob_account, _ = trio
    out = _close(db, alice, group, SEPTEMBER)
    out = _declare(db, bob, group, out, _transfer(alice, bob_account, "30"))
    _accept(db, alice, group, out, alice_account)

    def view(user):
        [history] = closure_service.list_closures(db, user_id=user.id, group_public_id=group.public_id, today=OCTOBER)
        return history.transfers[0]

    assert (view(bob).from_account.public_id, view(bob).to_account) == (bob_account.public_id, None)
    assert (view(alice).from_account, view(alice).to_account.public_id) == (None, alice_account.public_id)
    assert (view(clara).from_account, view(clara).to_account) == (None, None)
