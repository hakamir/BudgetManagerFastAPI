"""serialize_transaction on in-memory ORM objects: no database involved."""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from app.models import Account, Category, CategoryTranslation, Posting, Transaction, TransactionKind
from app.serializers.transactions import decompose_postings, serialize_transaction

NOW = datetime(2026, 1, 5, tzinfo=timezone.utc)


def _account(label: str) -> Account:
    return Account(public_id=uuid.uuid4(), label=label, currency="EUR")


def _category(**names: str) -> Category:
    return Category(
        public_id=uuid.uuid4(),
        translations=[CategoryTranslation(locale=locale.replace("_", "-"), name=name) for locale, name in names.items()],
    )


def _transaction(kind: TransactionKind, *postings: Posting) -> Transaction:
    return Transaction(
        public_id=uuid.uuid4(), kind=kind, currency="EUR", label="Label", description=None,
        booked_on=date(2026, 1, 5), postings=list(postings), created_at=NOW, updated_at=NOW,
    )


def test_expense():
    account, category = _account("Checking"), _category(en_US="Food")
    transaction = _transaction(
        TransactionKind.EXPENSE,
        Posting(category=category, amount=Decimal("50")),
        Posting(account=account, amount=Decimal("-50")),
    )

    legs = decompose_postings(transaction)
    assert (legs.amount, legs.account, legs.counterparty_account, legs.category) == (Decimal("50"), account, None, category)

    out = serialize_transaction(transaction, "fr-FR")
    assert (out.amount, out.account.label, out.category.name, out.counterparty_account) == (
        Decimal("50"), "Checking", "Food", None,  # fr-FR missing: en-US fallback
    )


def test_income():
    account = _account("Checking")
    legs = decompose_postings(_transaction(
        TransactionKind.INCOME,
        Posting(category=_category(en_US="Salary"), amount=Decimal("-2000")),
        Posting(account=account, amount=Decimal("2000")),
    ))

    assert (legs.amount, legs.account) == (Decimal("2000"), account)


def test_transfer_whatever_the_postings_order():
    source, destination = _account("Checking"), _account("Savings")
    transaction = _transaction(
        TransactionKind.TRANSFER,
        Posting(account=destination, amount=Decimal("30")),
        Posting(account=source, amount=Decimal("-30")),
    )

    out = serialize_transaction(transaction, "en-US")
    assert (out.amount, out.account.label, out.counterparty_account.label, out.category) == (
        Decimal("30"), "Checking", "Savings", None,
    )


def test_untranslated_category_is_null():
    transaction = _transaction(
        TransactionKind.EXPENSE,
        Posting(category=_category(fr_FR="Alimentation"), amount=Decimal("10")),
        Posting(account=_account("Checking"), amount=Decimal("-10")),
    )

    assert serialize_transaction(transaction, "de-DE").category is None


def test_entry_without_category_leg_is_rejected():
    transaction = _transaction(TransactionKind.EXPENSE, Posting(account=_account("Checking"), amount=Decimal("-10")))

    with pytest.raises(ValueError):
        decompose_postings(transaction)
