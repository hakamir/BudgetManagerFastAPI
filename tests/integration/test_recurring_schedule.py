"""
Recurring transactions with an injected `today`: every service call below
schedules against a fixed date, whatever the real one.
"""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.domain.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import Posting, RecurrenceUnit, RecurringTransaction, Transaction, TransactionKind
from app.schemas.recurring import (
    RecurringEntryStructuralUpdate,
    RecurringEntryWrite,
    RecurringRevisionCorrect,
    RecurringRevisionCreate,
)
from app.services import recurring as recurring_service
from app.services.scheduling import reschedule
from tests.factories import make_account, make_category, make_user

LOCALE = "en-US"
START = date(2099, 1, 31)
BEFORE_START = date(2099, 1, 1)


@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def account(db, user):
    return make_account(db, user)


@pytest.fixture
def category(db):
    return make_category(db)


def _create(db, user, account, category, today=BEFORE_START, **overrides) -> RecurringTransaction:
    payload = RecurringEntryWrite(**{
        "kind": TransactionKind.EXPENSE, "amount": Decimal("100"), "currency": "EUR", "label": "Rent",
        "interval_unit": RecurrenceUnit.MONTH, "start_date": START,
        "account_public_id": account.public_id, "category_public_id": category.public_id,
        **overrides,
    })
    created = recurring_service.create_recurring(db, user.id, payload, LOCALE, today=today)
    return db.scalar(select(RecurringTransaction).where(RecurringTransaction.public_id == created.public_id))


def _booked_category_amounts(db, recurring) -> dict[date, Decimal]:
    rows = db.execute(
        select(Transaction.booked_on, Posting.amount)
        .join(Posting, Posting.transaction_id == Transaction.id)
        .where(Transaction.recurring_transaction_id == recurring.id, Posting.category_id.is_not(None))
    ).all()
    return {booked_on: amount for booked_on, amount in rows}


def _revise(db, user, recurring, effective_from, amount):
    return recurring_service.create_recurring_revision(
        db, user.id, recurring.public_id,
        RecurringRevisionCreate(effective_from=effective_from, amount=Decimal(amount)), LOCALE, today=BEFORE_START,
    )


# ---------------------------------------------------------------------------
# Scheduling and backfill
# ---------------------------------------------------------------------------


def test_nothing_is_due_before_the_start(db, user, account, category):
    recurring = _create(db, user, account, category)

    assert recurring.next_run_on == START
    assert recurring.occurrences_generated == 0
    assert _booked_category_amounts(db, recurring) == {}


def test_backfill_at_creation(db, user, account, category):
    recurring = _create(db, user, account, category, today=date(2099, 3, 31), generate_previous_transactions=True)

    assert sorted(_booked_category_amounts(db, recurring)) == [date(2099, 1, 31), date(2099, 2, 28), date(2099, 3, 31)]
    assert recurring.next_run_on == date(2099, 4, 30)


def test_backfill_books_due_occurrences_with_the_revision_in_force(db, user, account, category):
    recurring = _create(db, user, account, category)
    _revise(db, user, recurring, date(2099, 3, 1), "120")

    reschedule(db, recurring, today=date(2099, 4, 30), backfill=True)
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

    reschedule(db, recurring, today=date(2099, 2, 28), backfill=True)
    db.flush()
    reschedule(db, recurring, today=date(2099, 3, 31), backfill=True)
    db.flush()

    assert sorted(_booked_category_amounts(db, recurring)) == [date(2099, 1, 31), date(2099, 2, 28), date(2099, 3, 31)]
    assert recurring.occurrences_generated == 3


def test_max_occurrences_deactivates_the_rule(db, user, account, category):
    recurring = _create(db, user, account, category, max_occurrences=2)

    reschedule(db, recurring, today=date(2099, 12, 31), backfill=True)
    db.flush()

    assert len(_booked_category_amounts(db, recurring)) == 2
    assert not recurring.is_active


def test_end_date_before_start_is_rejected_on_update(db, user, account, category):
    recurring = _create(db, user, account, category)

    with pytest.raises(InvalidInputError):
        recurring_service.update_recurring(db, user.id, recurring.public_id, RecurringEntryStructuralUpdate(
            kind=TransactionKind.EXPENSE, label="Rent", interval_unit=RecurrenceUnit.MONTH,
            end_date=date(2098, 12, 31),
            account_public_id=account.public_id, category_public_id=category.public_id,
        ), LOCALE, today=BEFORE_START)


# ---------------------------------------------------------------------------
# Revisions
# ---------------------------------------------------------------------------


def test_revision_on_an_existing_date_replaces_its_amount(db, user, account, category):
    recurring = _create(db, user, account, category)

    _revise(db, user, recurring, START, "150")

    assert [(r.effective_from, r.amount) for r in recurring_service.list_recurring_revisions(
        db, user.id, recurring.public_id,
    )] == [(START, Decimal("150"))]


def test_correct_revision_rejects_a_taken_date(db, user, account, category):
    recurring = _create(db, user, account, category)
    _revise(db, user, recurring, date(2099, 6, 1), "120")
    later = next(r for r in recurring.revisions if r.effective_from == date(2099, 6, 1))

    with pytest.raises(ConflictError):
        recurring_service.correct_recurring_revision(
            db, user.id, recurring.public_id, later.public_id,
            RecurringRevisionCorrect(effective_from=START, amount=Decimal("120")), LOCALE, today=BEFORE_START,
        )


def test_last_revision_cannot_be_deleted(db, user, account, category):
    recurring = _create(db, user, account, category)
    [only] = recurring.revisions

    with pytest.raises(ConflictError):
        recurring_service.delete_recurring_revision(
            db, user.id, recurring.public_id, only.public_id, LOCALE, today=BEFORE_START,
        )


def test_deleting_the_first_revision_moves_the_start(db, user, account, category):
    recurring = _create(db, user, account, category)
    _revise(db, user, recurring, date(2099, 6, 30), "120")
    first = next(r for r in recurring.revisions if r.effective_from == START)

    read = recurring_service.delete_recurring_revision(
        db, user.id, recurring.public_id, first.public_id, LOCALE, today=BEFORE_START,
    )

    assert (read.start_date, read.next_run_on) == (date(2099, 6, 30), date(2099, 6, 30))


def test_unknown_revision_is_not_found(db, user, account, category):
    recurring = _create(db, user, account, category)
    _revise(db, user, recurring, date(2099, 6, 1), "120")

    with pytest.raises(NotFoundError):
        recurring_service.delete_recurring_revision(
            db, user.id, recurring.public_id, account.public_id, LOCALE, today=BEFORE_START,
        )


# ---------------------------------------------------------------------------
# Deletion
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("with_transactions", "kept"), [(False, 2), (True, 0)])
def test_delete_recurring(db, user, account, category, with_transactions, kept):
    recurring = _create(db, user, account, category, today=date(2099, 2, 28), generate_previous_transactions=True)
    recurring_id = recurring.id

    recurring_service.delete_recurring(db, user.id, recurring.public_id, with_transactions=with_transactions)

    remaining = db.scalars(select(Transaction).where(Transaction.label == "Rent")).all()
    assert len(remaining) == kept
    assert all(t.recurring_transaction_id is None for t in remaining)
    assert db.get(RecurringTransaction, recurring_id) is None
