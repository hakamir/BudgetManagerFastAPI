from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domain.errors import ConflictError, InvalidInputError
from app.domain.sharing import (
    ensure_can_book_shared_transaction, ensure_matches_group_currency, ensure_payer_has_share,
    ensure_sharing_period_open, pick_booking_period, ensure_shareable_transaction, ensure_not_shared_elsewhere,
    ensure_can_delete_sharing_group,
)
from app.models import SharingMemberStatus, SharingPeriod, SharingPeriodStatus, TransactionKind, SharingGroup, \
    SharingGroupMember
from app.schemas.transaction import TransactionEntryWrite

OPEN = SharingPeriodStatus.OPEN


def _period(start: date, end: date) -> SharingPeriod:
    return SharingPeriod(starts_on=start, ends_on=end, status=OPEN)


SEPTEMBER = _period(date(2026, 9, 1), date(2026, 9, 30))
OCTOBER = _period(date(2026, 10, 1), date(2026, 10, 31))


def test_booking_period_contains_the_date():
    assert pick_booking_period([SEPTEMBER, OCTOBER], date(2026, 10, 12)) is OCTOBER


def test_forgotten_expense_goes_to_the_first_open_period():
    assert pick_booking_period([OCTOBER], date(2026, 9, 3)) is OCTOBER


def test_date_past_the_open_periods_has_no_period_yet():
    october = SharingPeriod(
        starts_on=date(2026, 10, 1), ends_on=date(2026, 10, 31),
        merged_count=1, status=SharingPeriodStatus.OPEN,
    )

    assert pick_booking_period([october], date(2026, 11, 2)) is None


def test_no_open_period_is_refused():
    with pytest.raises(ConflictError):
        pick_booking_period([], date(2026, 9, 3))


@pytest.mark.parametrize("status", [SharingMemberStatus.INVITED, SharingMemberStatus.LEFT])
def test_only_active_members_book(status):
    with pytest.raises(ConflictError):
        ensure_can_book_shared_transaction(status, archived=False)


def test_archived_group_refuses_bookings():
    with pytest.raises(ConflictError):
        ensure_can_book_shared_transaction(SharingMemberStatus.ACTIVE, archived=True)


def test_payer_needs_a_share():
    ensure_payer_has_share(1, [1, 2])
    with pytest.raises(ConflictError):
        ensure_payer_has_share(3, [1, 2])


def test_currency_must_match_the_group():
    ensure_matches_group_currency("EUR", "EUR")
    with pytest.raises(InvalidInputError):
        ensure_matches_group_currency("USD", "EUR")


@pytest.mark.parametrize("status", [SharingPeriodStatus.CLOSED, SharingPeriodStatus.SETTLED])
def test_closed_period_locks_its_transactions(status):
    with pytest.raises(ConflictError):
        ensure_sharing_period_open(status)
    ensure_sharing_period_open(SharingPeriodStatus.OPEN)


def _entry(kind: TransactionKind, **extra) -> dict:
    return dict(kind=kind, amount="10.00", label="x", booked_on=date(2026, 9, 15), currency="EUR",
                account_public_id=uuid4(), category_public_id=uuid4(), **extra)


def test_an_expense_can_carry_a_group():
    TransactionEntryWrite(**_entry(TransactionKind.EXPENSE, sharing_group_public_id=uuid4()))


def test_an_income_cannot_carry_a_group():
    with pytest.raises(ValidationError):
        TransactionEntryWrite(**_entry(TransactionKind.INCOME, sharing_group_public_id=uuid4()))


@pytest.mark.parametrize("kind", [TransactionKind.INCOME, TransactionKind.TRANSFER])
def test_only_expenses_are_shareable(kind):
    ensure_shareable_transaction(TransactionKind.EXPENSE)
    with pytest.raises(InvalidInputError):
        ensure_shareable_transaction(kind)


def test_a_transaction_belongs_to_at_most_one_group():
    ensure_not_shared_elsewhere(None, 1)
    ensure_not_shared_elsewhere(1, 1)
    with pytest.raises(ConflictError):
        ensure_not_shared_elsewhere(2, 1)


def test_deleting_a_group_needs_only_open_periods():
    group, creator = SharingGroup(created_by_id=1), SharingGroupMember(user_id=1)
    ensure_can_delete_sharing_group(creator, group, [SharingPeriodStatus.OPEN])
    with pytest.raises(ConflictError):
        ensure_can_delete_sharing_group(creator, group, [SharingPeriodStatus.OPEN, SharingPeriodStatus.CLOSED])
