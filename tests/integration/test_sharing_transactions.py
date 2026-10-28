from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, update

from app.domain.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import (
    AccountHolder, SharingGroup, SharingMemberStatus, SharingPeriod, SharingPeriodStatus, Transaction, TransactionKind,
)
from app.repositories import sharing as sharing_repo
from app.repositories import transactions as transaction_repo
from app.schemas.sharing import SharingGroupWrite, SharingTransactionsWrite
from app.schemas.transaction import TransactionEntryWrite
from app.services import sharing as sharing_service
from app.services.transactions import create_transactions, delete_transaction, update_transaction, list_transactions
from tests.factories import make_account, make_category, make_user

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


def test_date_past_the_open_periods_waits_for_a_period(db, alice, group, category):
    account = make_account(db, alice)

    _book(db, alice, _expense(account, category, group, booked_on=date(2026, 10, 2)))

    transaction = db.scalars(select(Transaction).where(Transaction.sharing_group_id == group.id)).one()
    assert transaction.sharing_period_id is None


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


def _join(db, group, user, status=SharingMemberStatus.ACTIVE):
    sharing_repo.add_sharing_group_member(
        db, group_id=group.id, user_id=user.id, status=status,
        joined_at=None if status is SharingMemberStatus.INVITED else NOW,
    )


def _list(db, user, group):
    return list_transactions(db, user.id, LOCALE, 50, 0, sharing_group=group.public_id)


def test_a_member_sees_the_group_expenses_without_the_account(db, alice, bob, group, category):
    _join(db, group, bob)
    _book(db, alice, _expense(make_account(db, alice), category, group))

    [item] = _list(db, bob, group).items

    assert item.account is None
    assert item.paid_by_user_public_id == alice.public_id
    assert item.amount == Decimal("42")
    assert item.sharing_group_public_id == group.public_id


def test_the_holder_still_sees_the_account(db, alice, group, category):
    account = make_account(db, alice)
    _book(db, alice, _expense(account, category, group))

    [item] = _list(db, alice, group).items

    assert item.account.public_id == account.public_id


def test_the_group_view_only_returns_that_groups_expenses(db, alice, bob, group, category):
    _join(db, group, bob)
    other = sharing_service.create_sharing_group(
        db=db, user_id=alice.id, payload=SharingGroupWrite(name="Other", currency="EUR"), today=TODAY, now=NOW,
    )
    account = make_account(db, alice)
    mine = _book(db, alice, _expense(account, category, group))
    _book(db, alice, _expense(account, category, other))
    _book(db, alice, _expense(account, category))  # not shared

    assert [item.public_id for item in _list(db, bob, group).items] == [mine.public_id]
    with pytest.raises(NotFoundError):
        _list(db, bob, other)


def test_a_non_member_cannot_view_a_group(db, bob, group):
    with pytest.raises(NotFoundError):
        _list(db, bob, group)


def test_an_invited_member_sees_no_expense(db, alice, bob, group, category):
    _join(db, group, bob, SharingMemberStatus.INVITED)
    _book(db, alice, _expense(make_account(db, alice), category, group))

    assert _list(db, bob, group).items == []


def test_shared_expenses_stay_out_of_the_regular_listing_of_non_holders(db, alice, bob, group, category):
    _join(db, group, bob)
    _book(db, alice, _expense(make_account(db, alice), category, group))

    assert list_transactions(db, bob.id, LOCALE, 50, 0).total == 0


def test_a_date_in_a_future_period_is_booked_in_it(db, alice, group, category):
    account = make_account(db, alice)
    september = _period(db, group)  # before adding another one: _period expects exactly one
    october = sharing_repo.add_sharing_period(
        db, group_id=group.id, terms_id=september.terms_id, starts_on=date(2026, 10, 1), ends_on=date(2026, 10, 31),
    )

    created = _book(db, alice, _expense(account, category, group, booked_on=date(2026, 10, 2)))

    assert _load(db, created).sharing_period_id == october.id


def test_an_expense_waiting_for_a_period_can_be_unlinked(db, alice, group, category):
    account = make_account(db, alice)
    created = _book(db, alice, _expense(account, category, group, booked_on=date(2026, 10, 2)))

    out = sharing_service.unlink_transactions_from_group(
        db=db, user_id=alice.id, group_public_id=group.public_id,
        payload=SharingTransactionsWrite(transaction_public_ids=[created.public_id]),
    )

    assert out.transaction_public_ids == [created.public_id]
    assert _load(db, created).sharing_group_id is None


def _other_group(db, alice) -> SharingGroup:
    out = sharing_service.create_sharing_group(
        db=db, user_id=alice.id, payload=SharingGroupWrite(name="Other", currency="EUR"), today=TODAY, now=NOW,
    )
    return db.scalars(select(SharingGroup).where(SharingGroup.public_id == out.public_id)).one()


def test_an_edit_locks_every_group_it_touches_before_the_row(db, alice, group, category, monkeypatch):
    account = make_account(db, alice)
    other = _other_group(db, alice)
    created = _book(db, alice, _expense(account, category, group))
    calls = []
    lock_groups, get_rows = sharing_repo.lock_sharing_groups, transaction_repo.get_accessible_transactions

    def record_groups(session, group_ids):
        calls.append(("groups", sorted(group_ids)))
        lock_groups(session, group_ids)

    def record_rows(*args, for_update=False, **kwargs):
        if for_update:
            calls.append(("row",))
        return get_rows(*args, for_update=for_update, **kwargs)

    monkeypatch.setattr(sharing_repo, "lock_sharing_groups", record_groups)
    monkeypatch.setattr(transaction_repo, "get_accessible_transactions", record_rows)

    update_transaction(db, alice.id, created.public_id, _expense(account, category, other), LOCALE)

    assert calls[:2] == [("groups", sorted([group.id, other.id])), ("row",)]  # the group it moves to included


def test_an_edit_is_refused_when_the_transaction_joined_a_group_meanwhile(db, alice, group, category, monkeypatch):
    account = make_account(db, alice)
    created = _book(db, alice, _expense(account, category))
    lock_groups = sharing_repo.lock_sharing_groups

    def link_concurrently(session, group_ids):
        lock_groups(session, group_ids)
        session.execute(  # another writer linked it between the first read and the row lock
            update(Transaction).where(Transaction.public_id == created.public_id).values(sharing_group_id=group.id))

    monkeypatch.setattr(sharing_repo, "lock_sharing_groups", link_concurrently)

    with pytest.raises(ConflictError, match="changed meanwhile"):
        update_transaction(db, alice.id, created.public_id, _expense(account, category), LOCALE)


# --- Joint accounts: every holder takes part ---------------------------------------------------------------------


@pytest.fixture
def carol(db):
    return make_user(db, "carol@example.test")


def test_an_expense_of_a_joint_account_is_shared_only_with_every_holder_in_the_group(db, alice, carol, group, category):
    account = make_account(db, alice, carol)  # Carol is not a member of the group

    with pytest.raises(ConflictError, match="Every holder of this account"):
        _book(db, alice, _expense(account, category, group))


def test_an_invited_holder_does_not_take_part_yet(db, alice, carol, group, category):
    _join(db, group, carol, SharingMemberStatus.INVITED)
    account = make_account(db, alice, carol)

    with pytest.raises(ConflictError, match="Every holder of this account"):
        _book(db, alice, _expense(account, category, group))


def test_an_expense_of_a_joint_account_is_shared_once_every_holder_is_active(db, alice, carol, group, category):
    _join(db, group, carol)
    account = make_account(db, alice, carol)

    created = _book(db, alice, _expense(account, category, group))

    assert created.sharing_group_public_id == group.public_id


def test_linking_an_expense_of_a_joint_account_needs_every_holder(db, alice, carol, group, category):
    account = make_account(db, alice, carol)
    created = _book(db, alice, _expense(account, category))

    with pytest.raises(ConflictError, match="Every holder of this account"):
        sharing_service.link_transactions_to_group(
            db, user_id=alice.id, group_public_id=group.public_id,
            payload=SharingTransactionsWrite(transaction_public_ids=[created.public_id]),
        )


def test_a_holder_outside_the_group_cannot_change_a_shared_expense(db, alice, carol, group, category):
    account = make_account(db, alice)
    created = _book(db, alice, _expense(account, category, group))
    account.holders.append(AccountHolder(user_id=carol.id))  # joins the account later: nothing changes retroactively
    db.flush()

    with pytest.raises(ConflictError, match="not an active member"):
        update_transaction(db, carol.id, created.public_id, _expense(account, category), LOCALE)  # would unlink it
    with pytest.raises(ConflictError, match="not an active member"):
        delete_transaction(db, carol.id, created.public_id)
    assert _load(db, created).sharing_group_id == group.id
