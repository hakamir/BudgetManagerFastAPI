from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.domain.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import (
    SharingGroup, SharingMemberStatus, SharingPeriod, SharingPeriodStatus, Transaction, TransactionKind,
)
from app.repositories import sharing as sharing_repo
from app.schemas.sharing import SharingGroupWrite
from app.schemas.transaction import TransactionEntryWrite
from app.services import sharing as sharing_service
from app.services.transactions import create_transactions, delete_transaction, update_transaction
from tests.factories import make_account, make_category, make_user  # adapt the import path if needed

TODAY = date(2026, 9, 15)
NOW = datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc)
LOCALE = "en-US"


@pytest.fixture
def alice(db):
    return make_user(db, "alice@example.test")


@pytest.fixture
def bob(db):
    return make_user(db, "bob@example.test")


@pytest.fixture
def group(db, alice) -> SharingGroup:
    out = sharing_service.create_sharing_group(
        db=db, user_id=alice.id, payload=SharingGroupWrite(name="Home", currency="EUR"), today=TODAY, now=NOW,
    )
    return db.scalars(select(SharingGroup).where(SharingGroup.public_id == out.public_id)).one()


@pytest.fixture
def category(db):
    return make_category(db)


def _expense(account, category, group=None, *, booked_on=date(2026, 9, 10), currency="EUR"):
    return TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("42"), currency=currency, label="Groceries",
        booked_on=booked_on, account_public_id=account.public_id, category_public_id=category.public_id,
        sharing_group_public_id=group.public_id if group else None,
    )


def _book(db, user, item):
    [created] = create_transactions(db, user.id, [item], LOCALE)
    return created


def _load(db, created) -> Transaction:
    return db.scalars(select(Transaction).where(Transaction.public_id == created.public_id)).one()


def _period(db, group) -> SharingPeriod:
    return db.scalars(select(SharingPeriod).where(SharingPeriod.group_id == group.id)).one()


def test_shared_expense_is_booked_in_the_open_period_with_its_payer(db, alice, group, category):
    account = make_account(db, alice)

    created = _book(db, alice, _expense(account, category, group))

    transaction = _load(db, created)
    account_leg = next(posting for posting in transaction.postings if posting.account_id is not None)
    assert created.sharing_group_public_id == group.public_id
    assert transaction.sharing_group_id == group.id
    assert transaction.sharing_period_id == _period(db, group).id
    assert account_leg.attributed_to_id == alice.id
    assert sharing_repo.load_paid_totals(db, [transaction.sharing_period_id]) == {
        transaction.sharing_period_id: {alice.id: Decimal("42")}
    }


def test_a_regular_expense_has_no_group_and_no_payer(db, alice, category):
    account = make_account(db, alice)

    created = _book(db, alice, _expense(account, category))

    transaction = _load(db, created)
    assert created.sharing_group_public_id is None
    assert transaction.sharing_period_id is None
    assert all(posting.attributed_to_id is None for posting in transaction.postings)


def test_forgotten_expense_goes_to_the_first_open_period(db, alice, group, category):
    account = make_account(db, alice)

    created = _book(db, alice, _expense(account, category, group, booked_on=date(2026, 8, 20)))

    transaction = _load(db, created)
    assert transaction.booked_on == date(2026, 8, 20)
    assert transaction.sharing_period_id == _period(db, group).id


def test_date_past_the_open_periods_is_refused(db, alice, group, category):
    account = make_account(db, alice)

    with pytest.raises(ConflictError):
        _book(db, alice, _expense(account, category, group, booked_on=date(2026, 10, 2)))


def test_member_without_a_share_cannot_book(db, alice, bob, group, category):
    sharing_repo.add_sharing_group_member(
        db, group_id=group.id, user_id=bob.id, status=SharingMemberStatus.ACTIVE, joined_at=NOW,
    )
    account = make_account(db, bob)

    with pytest.raises(ConflictError):
        _book(db, bob, _expense(account, category, group))


def test_non_member_gets_a_404(db, alice, bob, group, category):
    account = make_account(db, bob)

    with pytest.raises(NotFoundError):
        _book(db, bob, _expense(account, category, group))


def test_invited_member_cannot_book(db, alice, bob, group, category):
    sharing_repo.add_sharing_group_member(db, group_id=group.id, user_id=bob.id, status=SharingMemberStatus.INVITED)
    account = make_account(db, bob)

    with pytest.raises(ConflictError):
        _book(db, bob, _expense(account, category, group))


def test_currency_must_match_the_group(db, alice, group, category):
    account = make_account(db, alice)

    with pytest.raises(InvalidInputError):
        _book(db, alice, _expense(account, category, group, currency="USD"))


def test_closed_period_locks_edit_and_delete(db, alice, group, category):
    account = make_account(db, alice)
    created = _book(db, alice, _expense(account, category, group))
    _period(db, group).status = SharingPeriodStatus.CLOSED
    db.flush()

    with pytest.raises(ConflictError):
        update_transaction(db, alice.id, created.public_id, _expense(account, category, group), LOCALE)
    with pytest.raises(ConflictError):
        delete_transaction(db, alice.id, created.public_id)


def test_edit_keeps_the_payer_when_a_co_holder_edits(db, alice, bob, group, category):
    sharing_repo.add_sharing_group_member(
        db, group_id=group.id, user_id=bob.id, status=SharingMemberStatus.ACTIVE, joined_at=NOW,
    )
    account = make_account(db, alice, bob)  # joint account
    created = _book(db, alice, _expense(account, category, group))

    # bob has no share in the period rules, so he cannot become the payer by editing
    update_transaction(db, bob.id, created.public_id, _expense(account, category, group), LOCALE)

    account_leg = next(p for p in _load(db, created).postings if p.account_id is not None)
    assert account_leg.attributed_to_id == alice.id
