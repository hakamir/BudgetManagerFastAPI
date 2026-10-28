from datetime import date, datetime, timezone
from decimal import Decimal
from contextlib import nullcontext

import pytest
from sqlalchemy import select

from app.domain.errors import ConflictError, NotFoundError
from app.models import (
    SharingGroupMember, SharingPeriod, SharingPeriodBalance, SharingPeriodStatus, Transaction, TransactionKind,
)
from app.schemas.sharing import SharingPeriodsWrite
from app.schemas.transaction import TransactionEntryWrite
from app.services import sharing as sharing_service
from app.services.transactions import create_transactions
from tests.factories import make_account, make_category
import app.repositories.sharing as sharing_repo
from app.worker import tasks

TODAY = date(2026, 9, 15)
LOCALE = "en-US"


@pytest.fixture
def category(db):
    return make_category(db)


def _book(db, user, account, category, group, booked_on):
    item = TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("42"), currency="EUR", label="Groceries", booked_on=booked_on,
        account_public_id=account.public_id, category_public_id=category.public_id,
        sharing_group_public_id=group.public_id,
    )
    [created] = create_transactions(db, user.id, [item], LOCALE)
    return db.scalars(select(Transaction).where(Transaction.public_id == created.public_id)).one()


def _periods(db, group):
    return db.scalars(
        select(SharingPeriod).where(SharingPeriod.group_id == group.id).order_by(SharingPeriod.starts_on)
    ).all()


def _create(db, user, group, count, today=TODAY):
    return sharing_service.create_future_periods(
        db=db, user_id=user.id, group_public_id=group.public_id, payload=SharingPeriodsWrite(count=count), today=today,
    )


def _sync(db, group, today):
    return sharing_service.sync_sharing_periods(db, group_id=group.id, today=today)


def test_future_periods_follow_the_latest_one_with_the_same_rules(db, alice, group):
    out = _create(db, alice, group, 2)

    assert [(p.starts_on, p.ends_on) for p in out.periods] == [
        (date(2026, 9, 1), date(2026, 9, 30)),
        (date(2026, 10, 1), date(2026, 10, 31)),
        (date(2026, 11, 1), date(2026, 11, 30)),
    ]
    assert len({period.terms_id for period in _periods(db, group)}) == 1


def test_a_non_member_cannot_create_periods(db, bob, group):
    with pytest.raises(NotFoundError):
        _create(db, bob, group, 1)


def test_an_expense_waiting_for_a_period_is_attached_when_it_is_created(db, alice, group, category):
    account = make_account(db, alice)
    expense = _book(db, alice, account, category, group, date(2026, 10, 20))
    assert expense.sharing_period_id is None

    _create(db, alice, group, 1)

    october = _periods(db, group)[1]
    assert db.get(Transaction, expense.id).sharing_period_id == october.id


def test_deleting_a_future_period_keeps_the_expense_in_the_group(db, alice, group, category):
    account = make_account(db, alice)
    _create(db, alice, group, 1)
    october = _periods(db, group)[1]
    expense = _book(db, alice, account, category, group, date(2026, 10, 20))
    assert expense.sharing_period_id == october.id

    out = sharing_service.delete_future_period(
        db=db, user_id=alice.id, group_public_id=group.public_id, period_public_id=october.public_id, today=TODAY,
    )

    db.expire_all()
    assert len(out.periods) == 1
    assert db.get(Transaction, expense.id).sharing_group_id == group.id
    assert db.get(Transaction, expense.id).sharing_period_id is None


def test_a_deleted_future_month_is_created_again_when_it_comes(db, alice, group, category):
    account = make_account(db, alice)
    _create(db, alice, group, 3)  # October, November, December
    november = _periods(db, group)[2]
    sharing_service.delete_future_period(
        db=db, user_id=alice.id, group_public_id=group.public_id, period_public_id=november.public_id, today=TODAY,
    )
    expense = _book(db, alice, account, category, group, date(2026, 11, 20))
    assert expense.sharing_period_id is None  # waits: November is a gap

    assert group.id in _to_sync(db, date(2026, 11, 5))
    result = _sync(db, group, date(2026, 11, 5))

    starts = [period.starts_on for period in _periods(db, group)]
    assert result.created == 1
    assert starts == [date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1), date(2026, 12, 1)]
    db.expire_all()
    assert db.get(Transaction, expense.id).sharing_period_id == _periods(db, group)[2].id


def test_a_period_that_has_started_cannot_be_deleted(db, alice, group):
    september = _periods(db, group)[0]

    with pytest.raises(ConflictError):
        sharing_service.delete_future_period(
            db=db, user_id=alice.id, group_public_id=group.public_id, period_public_id=september.public_id,
            today=TODAY,
        )


def test_sync_creates_the_current_period_and_keeps_the_past_one(db, group):
    result = _sync(db, group, date(2026, 10, 5))

    assert result.created == 1
    assert len(_periods(db, group)) == 2


def test_sync_creates_the_missing_periods_and_attaches_the_expenses_that_waited(db, alice, group, category):
    account = make_account(db, alice)
    in_september = _book(db, alice, account, category, group, date(2026, 9, 10))
    in_october = _book(db, alice, account, category, group, date(2026, 10, 20))  # waits: no October period yet

    result = _sync(db, group, date(2026, 11, 5))

    september, october, november = _periods(db, group)
    assert result.created == 2
    assert (october.starts_on, october.ends_on) == (date(2026, 10, 1), date(2026, 10, 31))
    assert november.starts_on == date(2026, 11, 1)
    db.expire_all()
    assert db.get(Transaction, in_september.id).sharing_period_id == september.id
    assert db.get(Transaction, in_october.id).sharing_period_id == october.id


def test_sync_is_idempotent(db, group):
    _sync(db, group, date(2026, 11, 5))

    result = _sync(db, group, date(2026, 11, 5))

    assert result.created == 0


def _to_sync(db, today):
    return list(sharing_repo.list_group_ids_to_sync(db, today))


def _add_period(db, group, starts_on, ends_on):
    terms_id = _periods(db, group)[0].terms_id
    sharing_repo.add_sharing_period(db, group_id=group.id, terms_id=terms_id, starts_on=starts_on, ends_on=ends_on)


def test_a_covered_group_is_not_synced(db, group):
    assert group.id not in _to_sync(db, date(2026, 9, 15))


def test_a_group_without_a_period_covering_today_is_synced(db, group):
    assert group.id in _to_sync(db, date(2026, 10, 5))


def test_a_group_with_several_unclosed_past_periods_and_a_current_one_is_not_synced(db, group):
    _add_period(db, group, date(2026, 10, 1), date(2026, 10, 31))
    _add_period(db, group, date(2026, 11, 1), date(2026, 11, 30))

    assert group.id not in _to_sync(db, date(2026, 11, 5))  # September and October are past and unclosed: left as is


def test_a_group_with_one_past_period_and_a_current_one_is_not_synced(db, group):
    _add_period(db, group, date(2026, 10, 1), date(2026, 10, 31))

    assert group.id not in _to_sync(db, date(2026, 10, 5))


def test_an_archived_group_is_not_synced(db, group):
    group.archived_at = datetime(2026, 10, 1, tzinfo=timezone.utc)
    db.flush()

    assert group.id not in _to_sync(db, date(2026, 10, 5))


def test_dispatch_sends_one_task_per_group_with_the_same_date(db, group, monkeypatch):
    calls = []
    monkeypatch.setattr(tasks, "SessionLocal", lambda: nullcontext(db))
    monkeypatch.setattr(tasks.sync_group_periods, "delay", lambda *args: calls.append(args))

    dispatched = tasks.dispatch_period_sync("2026-10-05")

    assert dispatched == len(calls)
    assert (group.id, "2026-10-05") in calls


def test_periods_lists_every_period_oldest_first_and_flags_the_current_one(db, alice, group):
    out = _create(db, alice, group, 2)

    assert [period.starts_on for period in out.periods] == [date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1)]
    assert out.current_period_public_id == _periods(db, group)[0].public_id


def test_a_closed_period_is_read_from_its_snapshot(db, alice, group):
    september = _periods(db, group)[0]
    member = db.scalars(select(SharingGroupMember).where(
        SharingGroupMember.group_id == group.id, SharingGroupMember.user_id == alice.id)).one()
    september.status = SharingPeriodStatus.CLOSED
    db.add(SharingPeriodBalance(
        period_id=september.id, member_id=member.id, paid_amount=Decimal("40"), due_amount=Decimal("25"),
        carried_in_amount=Decimal("1"), settled_amount=Decimal("0"), carried_out_amount=Decimal("16")))
    db.flush()
    db.expire_all()

    out = sharing_service.get_sharing_group(db, user_id=alice.id, public_id=group.public_id, today=TODAY)

    [closed] = out.periods
    [line] = closed.balances
    assert closed.status is SharingPeriodStatus.CLOSED
    assert (line.paid_amount, line.due_amount, line.carried_in_amount, line.net_amount) == (
        Decimal("40"), Decimal("25"), Decimal("1"), Decimal("16"))
    assert out.current_period_public_id == closed.public_id
