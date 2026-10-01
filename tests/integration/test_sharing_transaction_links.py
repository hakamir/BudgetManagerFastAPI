from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.domain.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import (
    SharingMemberStatus, SharingPeriod, SharingPeriodStatus, Transaction, TransactionKind,
)
from app.models.category import CategoryType
from app.repositories import sharing as sharing_repo
from app.schemas.sharing import SharingGroupWrite, SharingTransactionsWrite
from app.schemas.transaction import TransactionEntryWrite
from app.services import sharing as sharing_service
from app.services.transactions import create_transactions
from tests.factories import make_account, make_category

TODAY = date(2026, 9, 15)
NOW = datetime(2026, 9, 15, 10, 0, tzinfo=timezone.utc)
LOCALE = "en-US"


def _join(db, group, user, status=SharingMemberStatus.ACTIVE):
    sharing_repo.add_sharing_group_member(
        db, group_id=group.id, user_id=user.id, status=status,
        joined_at=None if status is SharingMemberStatus.INVITED else NOW,
    )


def _expense(db, user, *, group=None, amount="42", currency="EUR", booked_on=date(2026, 9, 10),
             category_type=CategoryType.EXPENSE, kind=TransactionKind.EXPENSE):
    [created] = create_transactions(db, user.id, [TransactionEntryWrite(
        kind=kind, amount=Decimal(amount), currency=currency, label="Groceries", booked_on=booked_on,
        account_public_id=make_account(db, user).public_id,
        category_public_id=make_category(db, category_type=category_type).public_id,
        sharing_group_public_id=group.public_id if group else None,
    )], LOCALE)
    return created


def _row(db, created) -> Transaction:
    return db.scalars(select(Transaction).where(Transaction.public_id == created.public_id)).one()


def _period(db, group) -> SharingPeriod:
    return db.scalars(select(SharingPeriod).where(SharingPeriod.group_id == group.id)).one()


def _payload(*transactions):
    return SharingTransactionsWrite(transaction_public_ids=[t.public_id for t in transactions])


def _link(db, user, group, *transactions):
    return sharing_service.link_transactions_to_group(
        db, user_id=user.id, group_public_id=group.public_id, payload=_payload(*transactions))


def _unlink(db, user, group, *transactions):
    return sharing_service.unlink_transactions_from_group(
        db, user_id=user.id, group_public_id=group.public_id, payload=_payload(*transactions))


def _other_group(db, owner):
    return sharing_service.create_sharing_group(
        db=db, user_id=owner.id, payload=SharingGroupWrite(name="Other", currency="EUR"), today=TODAY, now=NOW)


def test_linking_books_the_expenses_in_the_open_period_with_the_caller_as_payer(db, alice, group):
    first, second = _expense(db, alice), _expense(db, alice, booked_on=date(2026, 9, 12))

    changed = _link(db, alice, group, first, second)

    period = _period(db, group)
    assert changed.transaction_public_ids == [first.public_id, second.public_id]
    for created in (first, second):
        row = _row(db, created)
        assert (row.sharing_group_id, row.sharing_period_id) == (group.id, period.id)
        assert next(p for p in row.postings if p.account_id).attributed_to_id == alice.id
    assert sharing_repo.load_paid_totals(db, [period.id]) == {period.id: {alice.id: Decimal("84")}}


def test_linking_what_is_already_in_the_group_changes_nothing(db, alice, group):
    created = _expense(db, alice, group=group)

    assert _link(db, alice, group, created).transaction_public_ids == []


def test_an_expense_of_another_group_must_be_unlinked_first(db, alice, group):
    other = _other_group(db, alice)
    created = _expense(db, alice)
    _link(db, alice, other, created)

    with pytest.raises(ConflictError):
        _link(db, alice, group, created)
    with pytest.raises(ConflictError):
        _unlink(db, alice, group, created)


def test_only_expenses_can_be_linked(db, alice, group):
    income = _expense(db, alice, kind=TransactionKind.INCOME, category_type=CategoryType.INCOME)

    with pytest.raises(InvalidInputError):
        _link(db, alice, group, income)


def test_the_currency_must_match_the_group(db, alice, group):
    with pytest.raises(InvalidInputError):
        _link(db, alice, group, _expense(db, alice, currency="USD"))


def test_a_batch_with_someone_elses_expense_changes_nothing(db, alice, bob, group):
    _join(db, group, bob)
    mine, theirs = _expense(db, alice), _expense(db, bob)

    with pytest.raises(NotFoundError):
        _link(db, alice, group, mine, theirs)

    assert _row(db, mine).sharing_group_id is None


def test_a_non_member_gets_a_404(db, bob, group):
    with pytest.raises(NotFoundError):
        _link(db, bob, group, _expense(db, bob))


def test_an_invited_member_cannot_link(db, bob, group):
    _join(db, group, bob, SharingMemberStatus.INVITED)

    with pytest.raises(ConflictError):
        _link(db, bob, group, _expense(db, bob))


def test_a_payer_without_a_share_cannot_link(db, bob, group):
    _join(db, group, bob)  # active, but the rules in force do not cover him yet

    with pytest.raises(ConflictError):
        _link(db, bob, group, _expense(db, bob))


def test_nothing_can_be_linked_without_an_open_period(db, alice, group):
    _period(db, group).status = SharingPeriodStatus.CLOSED
    db.flush()

    with pytest.raises(ConflictError):
        _link(db, alice, group, _expense(db, alice))


def test_unlinking_clears_the_group_the_period_and_the_payer(db, alice, group):
    created = _expense(db, alice, group=group)
    period_id = _period(db, group).id

    changed = _unlink(db, alice, group, created)

    row = _row(db, created)
    assert changed.transaction_public_ids == [created.public_id]
    assert (row.sharing_group_id, row.sharing_period_id) == (None, None)
    assert all(posting.attributed_to_id is None for posting in row.postings)
    assert sharing_repo.load_paid_totals(db, [period_id]) == {}


def test_unlinking_an_unshared_expense_changes_nothing(db, alice, group):
    assert _unlink(db, alice, group, _expense(db, alice)).transaction_public_ids == []


def test_a_closed_period_locks_unlinking(db, alice, group):
    created = _expense(db, alice, group=group)
    _period(db, group).status = SharingPeriodStatus.CLOSED
    db.flush()

    with pytest.raises(ConflictError):
        _unlink(db, alice, group, created)


def test_deleting_a_group_unlinks_its_expenses(db, alice, group):
    created = _expense(db, alice, group=group)
    public_id = group.public_id

    sharing_service.delete_sharing_group(db=db, user_id=alice.id, public_id=public_id)

    row = _row(db, created)
    assert (row.sharing_group_id, row.sharing_period_id) == (None, None)
    assert all(posting.attributed_to_id is None for posting in row.postings)


def test_a_group_with_a_closed_period_cannot_be_deleted(db, alice, group):
    _period(db, group).status = SharingPeriodStatus.CLOSED
    db.flush()

    with pytest.raises(ConflictError):
        sharing_service.delete_sharing_group(db=db, user_id=alice.id, public_id=group.public_id)
