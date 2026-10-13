from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.domain.errors import ConflictError, NotFoundError
from app.models import (
    SharingClosure, SharingClosureStatus, SharingGroup, SharingPeriod, SharingPeriodStatus, SharingSplitMode,
    SharingTerms, SharingTermsStatus, Transaction, TransactionKind,
)
from app.schemas.sharing import (
    SharingClosureWrite, SharingGroupWrite, SharingInvitationWrite, SharingInviteWrite, SharingTermsWrite,
)
from app.schemas.transaction import TransactionEntryWrite
from app.services import sharing as sharing_service
from app.services import sharing_closures as closure_service
from app.services.transactions import create_transactions
from tests.factories import make_account, make_category, make_user
from tests.sharing_views import current_period_of

TODAY = date(2026, 9, 15)
NOW = datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc)
OCTOBER = date(2026, 10, 5)  # September is over
NOVEMBER = date(2026, 11, 5)  # September and October are over
CLOSING = datetime(2026, 10, 6, 9, 0, tzinfo=timezone.utc)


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


def _sync(db, group, today):
    sharing_service.sync_sharing_periods(db, group_id=group.id, today=today)


def _close(db, user, group, *starts_on, policy="carry", today=OCTOBER):
    return closure_service.create_closure(
        db, user_id=user.id, group_public_id=group.public_id, today=today, now=CLOSING,
        payload=SharingClosureWrite(
            period_public_ids=[_period(db, group, day).public_id for day in starts_on], remainder_policy=policy),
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


def _view(db, user, group, today=OCTOBER):
    return sharing_service.get_sharing_group(db, user_id=user.id, public_id=group.public_id, today=today)


def _by_user(period_out):
    return {line.user_public_id: line for line in period_out.balances}


def _period_out(out, starts_on):
    return next(period for period in out.periods if period.starts_on == starts_on)


SEPTEMBER = date(2026, 9, 1)
OCT_1 = date(2026, 10, 1)
NOV_1 = date(2026, 11, 1)


def test_a_group_of_one_is_closed_at_once(db, group, alice):
    _expense(db, alice, group)

    out = _close(db, alice, group, SEPTEMBER)

    assert out.closure is None
    september = _period_out(out, SEPTEMBER)
    assert (september.status, september.closed_at) == (SharingPeriodStatus.CLOSED, CLOSING)
    line = _by_user(september)[alice.public_id]
    assert (line.paid_amount, line.due_amount, line.carried_out_amount, line.waived_amount) == (
        Decimal("100"), Decimal("100"), Decimal("0"), Decimal("0"))
    assert [period.starts_on for period in out.periods] == [SEPTEMBER, OCT_1]
    assert current_period_of(out).starts_on == OCT_1
    assert current_period_of(out).status is SharingPeriodStatus.OPEN


def test_a_closure_waits_for_every_active_member(db, group, alice, bob):
    _join(db, alice, group, bob)
    _expense(db, alice, group)

    out = _close(db, alice, group, SEPTEMBER)

    closure = out.closure
    assert closure.status is SharingClosureStatus.PENDING
    assert [c.user_public_id for c in closure.confirmations] == [alice.public_id]
    assert closure.period_public_ids == [_period(db, group, SEPTEMBER).public_id]
    assert {r.user_public_id: r.amount for r in closure.residuals} == {
        alice.public_id: Decimal("50"), bob.public_id: Decimal("-50")}
    [suggested] = closure.suggested_transfers
    assert (suggested.from_user_public_id, suggested.to_user_public_id, suggested.amount) == (
        bob.public_id, alice.public_id, Decimal("50"))
    september = _period_out(out, SEPTEMBER)
    assert september.status is SharingPeriodStatus.OPEN
    assert september.closure_public_id == closure.public_id

    done = _confirm(db, bob, group, out)

    assert done.closure is None
    assert _period_out(done, SEPTEMBER).status is SharingPeriodStatus.CLOSED
    assert _period_out(done, SEPTEMBER).closure_public_id == closure.public_id


def test_the_remainder_is_carried_to_the_next_period(db, group, alice, bob):
    _join(db, alice, group, bob)
    _expense(db, alice, group)
    out = _close(db, alice, group, SEPTEMBER)

    done = _confirm(db, bob, group, out)

    closed = _by_user(_period_out(done, SEPTEMBER))
    assert (closed[alice.public_id].carried_out_amount, closed[bob.public_id].carried_out_amount) == (
        Decimal("50"), Decimal("-50"))
    assert closed[bob.public_id].waived_amount == Decimal("0")
    october = _by_user(current_period_of(done))
    assert (october[alice.public_id].carried_in_amount, october[bob.public_id].carried_in_amount) == (
        Decimal("50"), Decimal("-50"))
    assert (october[alice.public_id].net_amount, october[bob.public_id].net_amount) == (Decimal("50"), Decimal("-50"))


def test_the_carried_amount_enters_the_balances_of_the_next_period(db, group, alice, bob):
    _join(db, alice, group, bob)
    _expense(db, alice, group)
    done = _confirm(db, bob, group, _close(db, alice, group, SEPTEMBER))

    _expense(db, bob, group, amount="40", booked_on=date(2026, 10, 3))

    october = _by_user(current_period_of(_view(db, alice, group)))
    assert october[bob.public_id].net_amount == Decimal("-30")  # -50 carried + 40 paid - 20 due
    assert october[alice.public_id].net_amount == Decimal("30")
    assert done.closure is None


def test_the_remainder_can_be_waived(db, group, alice, bob):
    _join(db, alice, group, bob)
    _expense(db, alice, group)
    out = _close(db, alice, group, SEPTEMBER, policy="waive")

    done = _confirm(db, bob, group, out)

    closed = _by_user(_period_out(done, SEPTEMBER))
    assert (closed[alice.public_id].carried_out_amount, closed[alice.public_id].waived_amount) == (
        Decimal("0"), Decimal("50"))
    assert (closed[bob.public_id].carried_out_amount, closed[bob.public_id].waived_amount) == (
        Decimal("0"), Decimal("-50"))
    assert all(line.carried_in_amount == 0 for line in current_period_of(done).balances)


def test_periods_closed_together_chain_their_residuals_and_only_the_last_one_is_waived(db, group, alice, bob):
    _join(db, alice, group, bob)
    _sync(db, group, NOVEMBER)
    _expense(db, alice, group, amount="100", booked_on=date(2026, 9, 10))
    _expense(db, alice, group, amount="240", booked_on=date(2026, 10, 10))

    out = _close(db, alice, group, SEPTEMBER, OCT_1, policy="waive", today=NOVEMBER)
    done = _confirm(db, bob, group, out, today=NOVEMBER)

    september = _by_user(_period_out(done, SEPTEMBER))
    october = _by_user(_period_out(done, OCT_1))
    assert (september[bob.public_id].carried_out_amount, september[bob.public_id].waived_amount) == (
        Decimal("-50"), Decimal("0"))
    assert (october[bob.public_id].carried_in_amount, october[bob.public_id].net_amount) == (
        Decimal("-50"), Decimal("-170"))
    assert (october[bob.public_id].carried_out_amount, october[bob.public_id].waived_amount) == (
        Decimal("0"), Decimal("-170"))
    assert all(line.carried_in_amount == 0 for line in _period_out(done, NOV_1).balances)


def test_periods_are_closed_oldest_first_without_a_gap(db, group, alice):
    _sync(db, group, NOVEMBER)

    with pytest.raises(ConflictError):
        _close(db, alice, group, OCT_1, today=NOVEMBER)

    out = _close(db, alice, group, SEPTEMBER, OCT_1, today=NOVEMBER)

    assert [p.status for p in out.periods] == [
        SharingPeriodStatus.CLOSED, SharingPeriodStatus.CLOSED, SharingPeriodStatus.OPEN]


def test_a_period_cannot_be_closed_before_it_is_over(db, group, alice):
    with pytest.raises(ConflictError):
        _close(db, alice, group, SEPTEMBER, today=TODAY)


def test_an_unknown_period_is_not_found(db, group, alice):
    with pytest.raises(NotFoundError):
        closure_service.create_closure(
            db, user_id=alice.id, group_public_id=group.public_id, today=OCTOBER, now=CLOSING,
            payload=SharingClosureWrite(period_public_ids=[group.public_id]),
        )


def test_a_period_of_another_group_is_not_found(db, group, alice, bob):
    other = sharing_service.create_sharing_group(
        db=db, user_id=bob.id, payload=SharingGroupWrite(name="Other", currency="EUR"), today=TODAY, now=NOW,
    )
    foreign = db.scalars(select(SharingPeriod).where(
        SharingPeriod.group_id == select(SharingGroup.id).where(SharingGroup.public_id == other.public_id)
        .scalar_subquery())).one()

    with pytest.raises(NotFoundError):
        closure_service.create_closure(
            db, user_id=alice.id, group_public_id=group.public_id, today=OCTOBER, now=CLOSING,
            payload=SharingClosureWrite(period_public_ids=[foreign.public_id]),
        )


def test_only_one_closure_is_in_progress_at_a_time(db, group, alice, bob):
    _join(db, alice, group, bob)
    first = _close(db, alice, group, SEPTEMBER)

    with pytest.raises(ConflictError, match="already in progress"):
        _close(db, bob, group, SEPTEMBER)

    assert first.closure.period_public_ids == [_period(db, group, SEPTEMBER).public_id]  # nobody took its period


def test_a_period_already_closed_cannot_be_closed_again(db, group, alice):
    _close(db, alice, group, SEPTEMBER)

    with pytest.raises(ConflictError, match="open periods"):
        _close(db, alice, group, SEPTEMBER)


def test_what_a_closed_period_carried_out_enters_the_next_closure(db, group, alice, bob):
    _join(db, alice, group, bob)
    _sync(db, group, NOVEMBER)
    _expense(db, alice, group)
    _confirm(db, bob, group, _close(db, alice, group, SEPTEMBER, today=NOVEMBER), today=NOVEMBER)

    out = _close(db, alice, group, OCT_1, today=NOVEMBER)
    done = _confirm(db, bob, group, out, today=NOVEMBER)

    october = _by_user(_period_out(done, OCT_1))
    assert (october[bob.public_id].carried_in_amount, october[bob.public_id].net_amount) == (
        Decimal("-50"), Decimal("-50"))
    assert october[bob.public_id].carried_out_amount == Decimal("-50")
    assert _by_user(_period_out(done, NOV_1))[bob.public_id].carried_in_amount == Decimal("-50")


def test_cancelling_frees_the_periods(db, group, alice, bob):
    _join(db, alice, group, bob)
    out = _close(db, alice, group, SEPTEMBER)

    cancelled = _cancel(db, bob, group, out)

    assert cancelled.closure is None
    assert _period_out(cancelled, SEPTEMBER).closure_public_id is None
    assert _period_out(cancelled, SEPTEMBER).status is SharingPeriodStatus.OPEN
    closure = db.scalars(select(SharingClosure).where(SharingClosure.public_id == out.closure.public_id)).one()
    assert (closure.status, closure.decided_at) == (SharingClosureStatus.CANCELLED, CLOSING)
    assert _close(db, alice, group, SEPTEMBER).closure is not None  # a new one can start


def test_a_decided_closure_cannot_be_confirmed_nor_cancelled(db, group, alice, bob):
    _join(db, alice, group, bob)
    out = _close(db, alice, group, SEPTEMBER)
    _confirm(db, bob, group, out)

    with pytest.raises(ConflictError, match="already decided"):
        _confirm(db, bob, group, out)
    with pytest.raises(ConflictError, match="already decided"):
        _cancel(db, alice, group, out)


def test_confirming_twice_changes_nothing(db, group, alice, bob):
    _join(db, alice, group, bob)
    out = _close(db, alice, group, SEPTEMBER)

    again = _confirm(db, alice, group, out)

    assert again.closure.status is SharingClosureStatus.PENDING
    assert len(again.closure.confirmations) == 1


def test_an_invited_member_cannot_manage_a_closure(db, group, alice, bob):
    sharing_service.invite_sharing_member(
        db, user_id=alice.id, group_public_id=group.public_id, payload=SharingInviteWrite(email=bob.email),
        today=TODAY,
    )

    with pytest.raises(ConflictError):
        _close(db, bob, group, SEPTEMBER)


def test_a_non_member_gets_a_404(db, group, alice):
    stranger = make_user(db, "stranger@example.test")

    with pytest.raises(NotFoundError):
        _close(db, stranger, group, SEPTEMBER)


def test_an_expense_forgotten_in_a_closed_period_lands_in_the_open_one(db, group, alice, bob):
    _join(db, alice, group, bob)
    _expense(db, alice, group)
    done = _confirm(db, bob, group, _close(db, alice, group, SEPTEMBER))
    before = _by_user(_period_out(done, SEPTEMBER))

    created = _expense(db, alice, group, amount="30", booked_on=date(2026, 9, 20))

    transaction = db.scalars(select(Transaction).where(Transaction.public_id == created.public_id)).one()
    assert transaction.sharing_period_id == _period(db, group, OCT_1).id
    after = _view(db, alice, group)
    assert _by_user(_period_out(after, SEPTEMBER)) == before  # the closed period did not move


def test_rules_aimed_at_a_closed_period_are_cancelled(db, group, alice, bob):
    _join(db, alice, group, bob)
    sharing_service.propose_sharing_terms(
        db=db, user_id=alice.id, group_public_id=group.public_id, today=OCTOBER, now=NOW,
        payload=SharingTermsWrite(
            split_mode=SharingSplitMode.EQUAL, target_period_public_id=_period(db, group, SEPTEMBER).public_id),
    )
    pending = db.scalars(select(SharingTerms).where(
        SharingTerms.group_id == group.id, SharingTerms.status == SharingTermsStatus.PENDING)).one()

    _confirm(db, bob, group, _close(db, alice, group, SEPTEMBER))

    db.refresh(pending)
    assert (pending.status, pending.decided_at) == (SharingTermsStatus.CANCELLED, CLOSING)


def test_a_period_covering_today_exists_after_a_closure(db, group, alice):
    out = _close(db, alice, group, SEPTEMBER, today=NOVEMBER)  # nothing was created since September

    assert [p.starts_on for p in out.periods] == [SEPTEMBER, OCT_1, NOV_1]
    assert current_period_of(out).status is SharingPeriodStatus.OPEN
    assert current_period_of(out).starts_on == NOV_1


def test_expenses_waiting_for_a_period_are_attached_when_the_closure_creates_it(db, group, alice):
    created = _expense(db, alice, group, amount="30", booked_on=date(2026, 10, 2))
    waiting = db.scalars(select(Transaction).where(Transaction.public_id == created.public_id)).one()
    assert waiting.sharing_period_id is None

    _close(db, alice, group, SEPTEMBER)

    db.refresh(waiting)
    assert waiting.sharing_period_id == _period(db, group, OCT_1).id


def test_the_history_lists_every_closure_most_recent_first(db, group, alice, bob):
    _join(db, alice, group, bob)
    _expense(db, alice, group)
    first = _close(db, alice, group, SEPTEMBER)
    _cancel(db, bob, group, first)
    second = _close(db, alice, group, SEPTEMBER)
    _confirm(db, bob, group, second)

    history = closure_service.list_closures(db, user_id=bob.id, group_public_id=group.public_id, today=OCTOBER)

    assert [c.status for c in history] == [SharingClosureStatus.COMPLETED, SharingClosureStatus.CANCELLED]
    completed, cancelled = history
    assert completed.period_public_ids == [_period(db, group, SEPTEMBER).public_id]
    assert {r.user_public_id: r.amount for r in completed.residuals} == {
        alice.public_id: Decimal("50"), bob.public_id: Decimal("-50")}
    assert completed.suggested_transfers == []
    assert (cancelled.period_public_ids, cancelled.residuals) == ([], [])
