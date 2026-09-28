"""
Access rules (docs/CONVENTIONS.md, "Access control"), exercised through the repositories.

    owner      holds `shared` (with co_holder) and `private`
    co_holder  holds `shared`
    stranger   holds nothing of theirs
"""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.domain.errors import NotFoundError
from app.models import AccountHolder, RecurrenceUnit, Transaction, TransactionKind
from app.services.accounts import list_accounts
from app.services.recurring import create_recurring, list_recurring
from app.services.transactions import (
    create_transactions,
    delete_transaction,
    get_transaction,
    list_transactions,
    search_transactions,
    update_transaction,
)
from app.schemas.recurring import RecurringEntryWrite
from app.schemas.transaction import TransactionEntryWrite, TransactionTransferWrite
from tests.factories import make_account, make_category, make_user

LOCALE = "en-US"


@pytest.fixture
def world(db):
    owner, co_holder, stranger = make_user(db), make_user(db), make_user(db)
    shared = make_account(db, owner, co_holder, label="Shared")
    private = make_account(db, owner, label="Private")
    return SimpleNamespace(
        owner=owner, co_holder=co_holder, stranger=stranger,
        shared=shared, private=private, category=make_category(db),
    )


def _entry(world, account, label="Groceries", amount="42"):
    return TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal(amount), currency="EUR", label=label,
        booked_on=date(2026, 1, 5), account_public_id=account.public_id,
        category_public_id=world.category.public_id,
    )


def _book(db, world, account, label="Groceries"):
    [created] = create_transactions(db, world.owner.id, [_entry(world, account, label)], LOCALE)
    return created.public_id


def _listed(db, user) -> set:
    return {item.public_id for item in list_transactions(db, user.id, LOCALE, limit=50, offset=0).items}


def _found(db, user, q) -> set:
    return {item.public_id for item in search_transactions(db, user.id, q, LOCALE, limit=50, offset=0).items}


def _assert_not_found(call):
    with pytest.raises(NotFoundError):
        call()


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


def test_co_holder_sees_transactions_of_the_shared_account(db, world):
    public_id = _book(db, world, world.shared)

    assert get_transaction(db, world.co_holder.id, public_id, LOCALE).public_id == public_id
    assert public_id in _listed(db, world.co_holder)
    assert public_id in _found(db, world.co_holder, "Groceries")


def test_co_holder_does_not_see_transactions_of_other_accounts(db, world):
    public_id = _book(db, world, world.private)

    _assert_not_found(lambda: get_transaction(db, world.co_holder.id, public_id, LOCALE))
    assert public_id not in _listed(db, world.co_holder)
    assert public_id not in _found(db, world.co_holder, "Groceries")


def test_stranger_sees_nothing(db, world):
    public_id = _book(db, world, world.shared)

    _assert_not_found(lambda: get_transaction(db, world.stranger.id, public_id, LOCALE))
    assert _listed(db, world.stranger) == set()
    assert _found(db, world.stranger, "Groceries") == set()


def test_transfer_is_visible_through_either_leg(db, world):
    [transfer] = create_transactions(db, world.owner.id, [TransactionTransferWrite(
        kind=TransactionKind.TRANSFER, amount=Decimal("100"), currency="EUR", label="Savings",
        booked_on=date(2026, 1, 5),
        from_account_public_id=world.private.public_id, to_account_public_id=world.shared.public_id,
    )], LOCALE)

    assert transfer.public_id in _listed(db, world.co_holder)


def test_transfer_between_two_held_accounts_is_found_once(db, world):
    create_transactions(db, world.owner.id, [TransactionTransferWrite(
        kind=TransactionKind.TRANSFER, amount=Decimal("100"), currency="EUR", label="Savings",
        booked_on=date(2026, 1, 5),
        from_account_public_id=world.private.public_id, to_account_public_id=world.shared.public_id,
    )], LOCALE)

    found = search_transactions(db, world.owner.id, "Savings", LOCALE, limit=50, offset=0)

    assert (found.total, len(found.items)) == (1, 1)


def test_co_holder_can_update_and_delete(db, world):
    public_id = _book(db, world, world.shared)

    updated = update_transaction(db, world.co_holder.id, public_id, _entry(world, world.shared, "Market", "50"), LOCALE)
    assert (updated.label, updated.amount) == ("Market", Decimal("50"))

    delete_transaction(db, world.co_holder.id, public_id)
    assert db.scalar(select(Transaction).where(Transaction.public_id == public_id)) is None


def test_stranger_can_neither_update_nor_delete(db, world):
    public_id = _book(db, world, world.shared)

    _assert_not_found(lambda: update_transaction(db, world.stranger.id, public_id, _entry(world, world.shared), LOCALE))
    _assert_not_found(lambda: delete_transaction(db, world.stranger.id, public_id))


def test_access_follows_holders_not_the_creator(db, world):
    public_id = _book(db, world, world.shared)
    holding = db.scalar(select(AccountHolder).where(
        AccountHolder.account_id == world.shared.id, AccountHolder.user_id == world.owner.id,
    ))
    db.delete(holding)
    db.flush()
    db.expire_all()

    _assert_not_found(lambda: get_transaction(db, world.owner.id, public_id, LOCALE))
    assert get_transaction(db, world.co_holder.id, public_id, LOCALE).public_id == public_id


# ---------------------------------------------------------------------------
# Accounts, categories, recurring transactions
# ---------------------------------------------------------------------------


def test_accounts_are_listed_for_every_holder(db, world):
    assert {a.public_id for a in list_accounts(db, world.co_holder.id)} == {world.shared.public_id}
    assert {a.public_id for a in list_accounts(db, world.owner.id)} == {world.shared.public_id, world.private.public_id}
    assert list_accounts(db, world.stranger.id) == []


def test_cannot_book_on_an_account_one_does_not_hold(db, world):
    _assert_not_found(lambda: create_transactions(db, world.co_holder.id, [_entry(world, world.private)], LOCALE))


def test_categories_of_another_user_cannot_be_used(db, world):
    foreign_category = make_category(db, owner=world.stranger)
    entry = _entry(world, world.shared).model_copy(update={"category_public_id": foreign_category.public_id})

    _assert_not_found(lambda: create_transactions(db, world.owner.id, [entry], LOCALE))


def test_own_categories_can_be_used(db, world):
    own_category = make_category(db, owner=world.owner)
    entry = _entry(world, world.shared).model_copy(update={"category_public_id": own_category.public_id})

    [created] = create_transactions(db, world.owner.id, [entry], LOCALE)
    assert created.category.public_id == own_category.public_id


def test_recurring_transactions_are_shared_like_transactions(db, world):
    created = create_recurring(db, world.owner.id, RecurringEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("800"), currency="EUR", label="Rent",
        interval_unit=RecurrenceUnit.MONTH, start_date=date(2099, 1, 1),
        account_public_id=world.shared.public_id, category_public_id=world.category.public_id,
    ), LOCALE)

    def listed(user):
        return {item.public_id for item in list_recurring(
            db, user.id, LOCALE, limit=50, offset=0, account=None, is_active=None, kind=None,
            category_group_public_ids=None, next_run_from=None, next_run_to=None,
        ).items}

    assert created.public_id in listed(world.co_holder)
    assert listed(world.stranger) == set()
