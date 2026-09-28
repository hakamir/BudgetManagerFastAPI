from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.domain.errors import ConflictError, NotFoundError
from app.models import Account, TransactionKind
from app.models.account import AccountStatus
from app.services.transactions import create_transactions
from app.schemas.account import AccountCreate
from app.schemas.transaction import TransactionEntryWrite
from app.services import accounts as account_service
from tests.factories import make_account, make_category, make_user


@pytest.fixture
def user(db):
    return make_user(db)


def _exists(db, public_id) -> bool:
    return db.scalar(select(Account.id).where(Account.public_id == public_id)) is not None


def test_create_account_makes_the_creator_a_holder(db, user):
    created = account_service.create_account(db, user.id, AccountCreate(label="Checking", initial_balance=Decimal("10")))

    assert created.balance == Decimal("10")
    assert [a.public_id for a in account_service.list_accounts(db, user.id)] == [created.public_id]


def test_balance_adds_postings_to_the_initial_balance(db, user):
    account = make_account(db, user, initial_balance=Decimal("100"))
    create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("30"), currency="EUR", label="Lunch", booked_on=date(2026, 1, 5),
        account_public_id=account.public_id, category_public_id=make_category(db).public_id,
    )], "en-US")

    [listed] = account_service.list_accounts(db, user.id)
    assert listed.balance == Decimal("70")


def test_each_balance_only_sums_its_own_postings(db, user):
    category = make_category(db)
    empty, used = make_account(db, user, label="Empty"), make_account(db, user, label="Used")
    create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("30"), currency="EUR", label="Lunch", booked_on=date(2026, 1, 5),
        account_public_id=used.public_id, category_public_id=category.public_id,
    )], "en-US")

    assert {a.public_id: a.balance for a in account_service.list_accounts(db, user.id)} == {
        empty.public_id: Decimal("0"), used.public_id: Decimal("-30"),
    }


def test_unused_account_is_deleted(db, user):
    account = make_account(db, user)

    account_service.delete_account(db, user.id, account.public_id)

    assert not _exists(db, account.public_id)


def test_account_with_postings_is_not_deleted(db, user):
    account = make_account(db, user)
    create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("30"), currency="EUR", label="Lunch", booked_on=date(2026, 1, 5),
        account_public_id=account.public_id, category_public_id=make_category(db).public_id,
    )], "en-US")

    with pytest.raises(ConflictError):
        account_service.delete_account(db, user.id, account.public_id)
    assert _exists(db, account.public_id)


def test_archive_is_idempotent_and_moves_the_account_to_the_archived_list(db, user):
    account = make_account(db, user)
    first = datetime(2026, 1, 1, tzinfo=timezone.utc)

    account_service.archive_account(db, user.id, account.public_id, now=first)
    account_service.archive_account(db, user.id, account.public_id, now=datetime(2026, 6, 1, tzinfo=timezone.utc))

    assert (account.status, account.archived_at) == (AccountStatus.ARCHIVED, first)
    assert account_service.list_accounts(db, user.id) == []
    assert [a.public_id for a in account_service.list_accounts(db, user.id, AccountStatus.ARCHIVED)] == [account.public_id]

    with pytest.raises(ConflictError):
        account_service.delete_account(db, user.id, account.public_id)


def test_foreign_account_cannot_be_deleted_nor_archived(db, user):
    foreign = make_account(db, make_user(db))

    with pytest.raises(NotFoundError):
        account_service.delete_account(db, user.id, foreign.public_id)
    with pytest.raises(NotFoundError):
        account_service.archive_account(db, user.id, foreign.public_id)
