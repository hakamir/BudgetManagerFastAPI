"""
sync_schedule with an injected `today`.

Recurring transactions start in 2099: create_recurring still schedules against
the real date, so nothing is due at creation and every occurrence below comes
from the explicit sync_schedule calls.
"""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.domain.errors import InvalidInputError
from app.models import Posting, RecurrenceUnit, RecurringTransaction, Transaction, TransactionKind
from app.repositories.recurring import create_recurring, update_recurring_structural
from app.repositories.recurring.resolvers import sync_schedule
from app.repositories.recurring.revisions import add_revision
from app.schemas.recurring import RecurringEntryStructuralUpdate, RecurringEntryWrite
from tests.factories import make_account, make_category, make_user

LOCALE = "en-US"
START = date(2099, 1, 31)


@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def account(db, user):
    return make_account(db, user)


@pytest.fixture
def category(db):
    return make_category(db)


def _create(db, user, account, category, **overrides) -> RecurringTransaction:
    payload = RecurringEntryWrite(**{
        "kind": TransactionKind.EXPENSE, "amount": Decimal("100"), "currency": "EUR", "label": "Rent",
        "interval_unit": RecurrenceUnit.MONTH, "start_date": START,
        "account_public_id": account.public_id, "category_public_id": category.public_id,
        **overrides,
    })
    created = create_recurring(db, user.id, payload, LOCALE)
    return db.scalar(select(RecurringTransaction).where(RecurringTransaction.public_id == created.public_id))


def _booked_category_amounts(db, recurring) -> dict[date, Decimal]:
    rows = db.execute(
        select(Transaction.booked_on, Posting.amount)
        .join(Posting, Posting.transaction_id == Transaction.id)
        .where(Transaction.recurring_transaction_id == recurring.id, Posting.category_id.is_not(None))
    ).all()
    return {booked_on: amount for booked_on, amount in rows}


def test_nothing_is_due_before_the_start(db, user, account, category):
    recurring = _create(db, user, account, category)

    assert recurring.next_run_on == START
    assert recurring.occurrences_generated == 0
    assert _booked_category_amounts(db, recurring) == {}


def test_backfill_books_due_occurrences_with_the_revision_in_force(db, user, account, category):
    recurring = _create(db, user, account, category)
    add_revision(db, user.id, recurring, effective_from=date(2099, 3, 1), amount=Decimal("120"))

    sync_schedule(db, recurring, today=date(2099, 4, 30), generate_backfill=True)
    db.flush()

    assert _booked_category_amounts(db, recurring) == {
        date(2099, 1, 31): Decimal("100"),
        date(2099, 2, 28): Decimal("100"),
        date(2099, 3, 31): Decimal("120"),
        date(2099, 4, 30): Decimal("120"),
    }
    assert recurring.occurrences_generated == 4
    assert recurring.last_generated_on == date(2099, 4, 30)
    assert recurring.next_run_on == date(2099, 5, 31)
    assert recurring.is_active


def test_backfill_does_not_book_twice(db, user, account, category):
    recurring = _create(db, user, account, category)

    sync_schedule(db, recurring, today=date(2099, 2, 28), generate_backfill=True)
    db.flush()
    sync_schedule(db, recurring, today=date(2099, 3, 31), generate_backfill=True)
    db.flush()

    assert sorted(_booked_category_amounts(db, recurring)) == [date(2099, 1, 31), date(2099, 2, 28), date(2099, 3, 31)]
    assert recurring.occurrences_generated == 3


def test_max_occurrences_deactivates_the_rule(db, user, account, category):
    recurring = _create(db, user, account, category, max_occurrences=2)

    sync_schedule(db, recurring, today=date(2099, 12, 31), generate_backfill=True)
    db.flush()

    assert len(_booked_category_amounts(db, recurring)) == 2
    assert not recurring.is_active


def test_end_date_before_start_is_rejected_on_structural_update(db, user, account, category):
    recurring = _create(db, user, account, category)

    with pytest.raises(InvalidInputError):
        update_recurring_structural(db, user.id, recurring.public_id, RecurringEntryStructuralUpdate(
            kind=TransactionKind.EXPENSE, label="Rent", interval_unit=RecurrenceUnit.MONTH,
            end_date=date(2098, 12, 31),
            account_public_id=account.public_id, category_public_id=category.public_id,
        ), LOCALE)
