from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.models import Transaction, TransactionKind
from app.models.category import CategoryType
from app.repositories.transaction import create_transaction, update_transaction
from app.schemas.transaction import TransactionEntryWrite, TransactionTransferWrite
from tests.factories import make_account, make_category, make_user

LOCALE = "en-US"


def _entry(kind, amount, account, category):
    return TransactionEntryWrite(
        kind=kind, amount=Decimal(amount), currency="EUR", label="Entry", booked_on=date(2026, 1, 15),
        account_public_id=account.public_id, category_public_id=category.public_id,
    )


def _transfer(amount, source, destination):
    return TransactionTransferWrite(
        kind=TransactionKind.TRANSFER, amount=Decimal(amount), currency="EUR", label="Transfer",
        booked_on=date(2026, 1, 15),
        from_account_public_id=source.public_id, to_account_public_id=destination.public_id,
    )


def _legs(db, public_id) -> dict[tuple[int | None, int | None], Decimal]:
    """(account_id, category_id) -> amount, reloaded from the database."""
    db.expire_all()
    transaction = db.scalar(select(Transaction).where(Transaction.public_id == public_id))
    return {(p.account_id, p.category_id): p.amount for p in transaction.postings}


@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def account(db, user):
    return make_account(db, user)


def test_expense_debits_account_and_credits_category(db, user, account):
    category = make_category(db)
    [created] = create_transaction(db, user.id, [_entry(TransactionKind.EXPENSE, "50", account, category)], LOCALE)

    assert _legs(db, created["public_id"]) == {(account.id, None): Decimal("-50"), (None, category.id): Decimal("50")}


def test_income_credits_account_and_debits_category(db, user, account):
    category = make_category(db, category_type=CategoryType.INCOME)
    [created] = create_transaction(db, user.id, [_entry(TransactionKind.INCOME, "100", account, category)], LOCALE)

    assert _legs(db, created["public_id"]) == {(account.id, None): Decimal("100"), (None, category.id): Decimal("-100")}


def test_transfer_moves_amount_between_accounts(db, user, account):
    destination = make_account(db, user, label="Savings")
    [created] = create_transaction(db, user.id, [_transfer("30", account, destination)], LOCALE)

    assert _legs(db, created["public_id"]) == {(account.id, None): Decimal("-30"),
                                               (destination.id, None): Decimal("30")}


def test_kind_must_match_category_group_type(db, user, account):
    expense_category = make_category(db)

    with pytest.raises(HTTPException) as error:
        create_transaction(db, user.id, [_entry(TransactionKind.INCOME, "10", account, expense_category)], LOCALE)

    assert error.value.status_code == 422


def test_cannot_book_on_someone_else_account(db, user):
    foreign_account = make_account(db, make_user(db))

    with pytest.raises(HTTPException) as error:
        create_transaction(db, user.id, [_entry(TransactionKind.EXPENSE, "10", foreign_account, make_category(db))],
                           LOCALE)

    assert error.value.status_code == 404


def test_update_amount_rebuilds_postings(db, user, account):
    category = make_category(db)
    [created] = create_transaction(db, user.id, [_entry(TransactionKind.EXPENSE, "50", account, category)], LOCALE)

    update_transaction(db, user.id, created["public_id"], _entry(TransactionKind.EXPENSE, "80", account, category),
                       LOCALE)

    assert _legs(db, created["public_id"]) == {(account.id, None): Decimal("-80"), (None, category.id): Decimal("80")}


@pytest.mark.xfail(strict=True,
                   reason="update reads account_public_id/counterparty_account_public_id, not from_/to_account_public_id")
def test_update_transfer_changes_destination(db, user, account):
    first, second = make_account(db, user, label="A"), make_account(db, user, label="B")
    [created] = create_transaction(db, user.id, [_transfer("30", account, first)], LOCALE)

    update_transaction(db, user.id, created["public_id"], _transfer("30", account, second), LOCALE)

    assert _legs(db, created["public_id"]) == {(account.id, None): Decimal("-30"), (second.id, None): Decimal("30")}


@pytest.mark.xfail(strict=True, reason="same field-name mismatch: an expense cannot be turned into a transfer")
def test_update_expense_into_transfer(db, user, account):
    destination = make_account(db, user, label="Savings")
    [created] = create_transaction(db, user.id, [_entry(TransactionKind.EXPENSE, "50", account, make_category(db))],
                                   LOCALE)

    update_transaction(db, user.id, created["public_id"], _transfer("50", account, destination), LOCALE)

    assert _legs(db, created["public_id"]) == {(account.id, None): Decimal("-50"),
                                               (destination.id, None): Decimal("50")}
