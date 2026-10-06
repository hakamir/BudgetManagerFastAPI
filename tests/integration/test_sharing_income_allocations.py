from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from sqlalchemy import select, update

from app.domain.errors import ConflictError, InvalidInputError, NotFoundError
from app.models import SharingGroup, SharingMemberStatus, SharingSplitMode, TransactionKind, \
    SharingPeriod, SharingIncomeAllocation, Transaction, SharingPeriodStatus, SharingZeroIncomePolicy
from app.models.category import CategoryType
from app.repositories import sharing as sharing_repo
from app.schemas.sharing import SharingGroupWrite, SharingIncomeAllocationWrite, SharingTermsWrite, \
    SharingTermsVoteWrite, SharingPeriodsWrite
from app.schemas.transaction import TransactionEntryWrite
from app.services import sharing as sharing_service
from app.services.transactions import create_transactions, delete_transaction, get_transaction, update_transaction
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


def _join(db, group, user, status=SharingMemberStatus.ACTIVE):
    sharing_repo.add_sharing_group_member(
        db, group_id=group.id, user_id=user.id, status=status,
        joined_at=None if status is SharingMemberStatus.INVITED else NOW,
    )


def _transaction(db, user, *, kind=TransactionKind.INCOME, amount="2000", account=None,
                 booked_on=date(2026, 9, 10), currency="EUR"):
    category_type = CategoryType.INCOME if kind is TransactionKind.INCOME else CategoryType.EXPENSE
    account = account or make_account(db, user)
    [created] = create_transactions(db, user.id, [TransactionEntryWrite(
        kind=kind, amount=Decimal(amount), currency=currency, label="Salary", booked_on=booked_on,
        account_public_id=account.public_id,
        category_public_id=make_category(db, category_type=category_type).public_id,
    )], LOCALE)
    return created


def _allocate(db, user, group, transaction, amount="1500"):
    return sharing_service.update_income_allocation(
        db, user_id=user.id, group_public_id=group.public_id, transaction_public_id=transaction.public_id,
        payload=SharingIncomeAllocationWrite(amount=Decimal(amount)),
    )


def _list(db, user, group):
    return sharing_service.list_income_allocations(db, user_id=user.id, group_public_id=group.public_id)


def test_an_income_is_allocated_and_linked_to_its_transaction(db, alice, group):
    salary = _transaction(db, alice)

    out = _allocate(db, alice, group, salary)

    assert (out.amount, out.income_amount, out.transaction_public_id) == (
        Decimal("1500"), Decimal("2000"), salary.public_id)
    [link] = get_transaction(db, alice.id, salary.public_id, LOCALE).sharing_income_allocations
    assert (link.group_public_id, link.amount) == (group.public_id, Decimal("1500"))


def test_allocating_again_replaces_the_amount(db, alice, group):
    salary = _transaction(db, alice)
    _allocate(db, alice, group, salary, "1500")
    _allocate(db, alice, group, salary, "1000")

    [only] = _list(db, alice, group)
    assert only.amount == Decimal("1000")


def test_the_allocation_cannot_exceed_the_income(db, alice, group):
    with pytest.raises(InvalidInputError):
        _allocate(db, alice, group, _transaction(db, alice), "2000.01")


def test_can_allocate_income_across_multiple_groups(db, alice, group):
    new_group = sharing_service.create_sharing_group(
        db=db, user_id=alice.id, payload=SharingGroupWrite(name="New Group", currency="EUR"), today=TODAY, now=NOW,
    )
    salary = _transaction(db, alice)
    _allocate(db, alice, group, salary, "1500")
    _allocate(db, alice, new_group, salary, "500")
    assert [item.amount for item in _list(db, alice, group)] == [Decimal("1500")]
    assert [item.amount for item in _list(db, alice, new_group)] == [Decimal("500")]


def test_cannot_allocate_more_than_income_across_groups(db, alice, group):
    new_group = sharing_service.create_sharing_group(
        db=db, user_id=alice.id, payload=SharingGroupWrite(name="New Group", currency="EUR"), today=TODAY, now=NOW,
    )
    salary = _transaction(db, alice)
    _allocate(db, alice, group, salary, "1500")
    with pytest.raises(InvalidInputError):
        _allocate(db, alice, new_group, salary, "500.01")
    assert [item.amount for item in _list(db, alice, group)] == [Decimal("1500")]


def test_only_an_income_can_be_allocated(db, alice, group):
    with pytest.raises(InvalidInputError):
        _allocate(db, alice, group, _transaction(db, alice, kind=TransactionKind.EXPENSE))


def test_the_currency_must_match_the_group(db, alice, group):
    with pytest.raises(InvalidInputError):
        _allocate(db, alice, group, _transaction(db, alice, currency="USD"))


def test_someone_elses_income_is_a_404(db, alice, bob, group):
    _join(db, group, bob)

    with pytest.raises(NotFoundError):
        _allocate(db, bob, group, _transaction(db, alice))


def test_an_invited_member_cannot_allocate(db, alice, bob, group):
    _join(db, group, bob, SharingMemberStatus.INVITED)

    with pytest.raises(ConflictError):
        _allocate(db, bob, group, _transaction(db, bob))


def test_a_co_holder_cannot_take_over_an_allocated_income(db, alice, bob, group):
    _join(db, group, bob)
    salary = _transaction(db, alice, account=make_account(db, alice, bob))  # joint account
    _allocate(db, alice, group, salary)

    with pytest.raises(ConflictError):
        _allocate(db, bob, group, salary, "100")


def test_deleting_an_allocation_is_reserved_to_its_owner(db, alice, bob, group):
    _join(db, group, bob)
    salary = _transaction(db, alice, account=make_account(db, alice, bob))
    _allocate(db, alice, group, salary)

    with pytest.raises(NotFoundError):
        sharing_service.delete_income_allocation(
            db, user_id=bob.id, group_public_id=group.public_id, transaction_public_id=salary.public_id)

    sharing_service.delete_income_allocation(
        db, user_id=alice.id, group_public_id=group.public_id, transaction_public_id=salary.public_id)
    assert _list(db, alice, group) == []


def test_the_list_only_returns_the_callers_allocations(db, alice, bob, group):
    _join(db, group, bob)
    _allocate(db, alice, group, _transaction(db, alice))
    _allocate(db, bob, group, _transaction(db, bob), "800")

    assert [item.amount for item in _list(db, bob, group)] == [Decimal("800")]


def test_an_allocated_income_keeps_its_kind_and_cover(db, alice, group):
    account = make_account(db, alice)
    salary = _transaction(db, alice, account=account)
    _allocate(db, alice, group, salary, "1500")
    category = make_category(db, category_type=CategoryType.INCOME)

    def replacement(amount):
        return TransactionEntryWrite(
            kind=TransactionKind.INCOME, amount=Decimal(amount), currency="EUR", label="Salary",
            booked_on=date(2026, 9, 10), account_public_id=account.public_id, category_public_id=category.public_id,
        )

    with pytest.raises(ConflictError):
        update_transaction(db, alice.id, salary.public_id, replacement("1000"), LOCALE)
    update_transaction(db, alice.id, salary.public_id, replacement("1800"), LOCALE)


def test_deleting_the_income_removes_its_allocation(db, alice, group):
    salary = _transaction(db, alice)
    _allocate(db, alice, group, salary)

    delete_transaction(db, alice.id, salary.public_id)

    assert _list(db, alice, group) == []


def test_a_prorata_proposal_without_income_is_allowed_and_flagged(db, alice, bob, group):
    _join(db, group, bob)

    proposed = sharing_service.propose_sharing_terms(
        db, user_id=alice.id, group_public_id=group.public_id, today=TODAY, now=NOW,
        payload=SharingTermsWrite(target_period_public_id=_period_public_id(db, group),
                                  split_mode=SharingSplitMode.INCOME_PRORATA),
    )

    # Allowed even without any income: pending until bob votes.
    assert proposed.pending_terms.split_mode is SharingSplitMode.INCOME_PRORATA
    assert proposed.current_period.prorata_unavailable is False  # the rules in force are still equal

    voted = sharing_service.vote_on_sharing_terms(
        db, user_id=bob.id, group_public_id=group.public_id, terms_public_id=proposed.pending_terms.public_id,
        payload=SharingTermsVoteWrite(approved=True), today=TODAY, now=NOW,
    )

    assert voted.current_terms.split_mode is SharingSplitMode.INCOME_PRORATA
    assert voted.current_period.prorata_unavailable is True


def test_an_income_cannot_drop_below_the_total_allocated_to_its_groups(db, alice, group):
    other = sharing_service.create_sharing_group(
        db=db, user_id=alice.id, payload=SharingGroupWrite(name="Trip", currency="EUR"), today=TODAY, now=NOW,
    )
    account = make_account(db, alice)
    salary = _transaction(db, alice, account=account)
    _allocate(db, alice, group, salary, "1500")
    _allocate(db, alice, other, salary, "500")
    category = make_category(db, category_type=CategoryType.INCOME)

    def replacement(amount):
        return TransactionEntryWrite(
            kind=TransactionKind.INCOME, amount=Decimal(amount), currency="EUR", label="Salary",
            booked_on=date(2026, 9, 10), account_public_id=account.public_id, category_public_id=category.public_id,
        )

    with pytest.raises(ConflictError):
        update_transaction(db, alice.id, salary.public_id, replacement("1900"),
                           LOCALE)  # above the largest, below the sum
    update_transaction(db, alice.id, salary.public_id, replacement("2000"), LOCALE)


def _period_id(db, group):
    return db.scalar(select(SharingPeriod.id).where(SharingPeriod.group_id == group.id))


def _period_public_id(db, group):
    return db.scalar(select(SharingPeriod.public_id).where(SharingPeriod.group_id == group.id))


def _allocation_period_id(db, group, income):
    return db.scalar(
        select(SharingIncomeAllocation.period_id)
        .join(Transaction, Transaction.id == SharingIncomeAllocation.transaction_id)
        .where(Transaction.public_id == income.public_id, SharingIncomeAllocation.group_id == group.id)
    )


def _replace_income(db, user, income, account, *, booked_on, amount="2000"):
    return update_transaction(db, user.id, income.public_id, TransactionEntryWrite(
        kind=TransactionKind.INCOME, amount=Decimal(amount), currency="EUR", label="Salary", booked_on=booked_on,
        account_public_id=account.public_id,
        category_public_id=make_category(db, category_type=CategoryType.INCOME).public_id,
    ), LOCALE)


def _close_period(db, group):
    db.execute(update(SharingPeriod).where(SharingPeriod.group_id == group.id)
               .values(status=SharingPeriodStatus.CLOSED))
    db.expire_all()


def test_an_allocation_takes_the_period_of_its_income_date(db, alice, group):
    income = _transaction(db, alice, booked_on=date(2026, 9, 10))
    _allocate(db, alice, group, income)

    assert _allocation_period_id(db, group, income) == _period_id(db, group)


def test_a_forgotten_income_goes_to_the_first_open_period(db, alice, group):
    income = _transaction(db, alice, booked_on=date(2026, 8, 20))
    _allocate(db, alice, group, income)

    assert _allocation_period_id(db, group, income) == _period_id(db, group)


def test_an_income_after_the_last_period_waits_for_one(db, alice, group):
    income = _transaction(db, alice, booked_on=date(2026, 10, 12))
    _allocate(db, alice, group, income)

    assert _allocation_period_id(db, group, income) is None

    sharing_service.create_future_periods(
        db, user_id=alice.id, group_public_id=group.public_id, payload=SharingPeriodsWrite(count=1), today=TODAY)

    assert _allocation_period_id(db, group, income) is not None


def test_changing_the_date_of_an_income_rebooks_its_allocation(db, alice, group):
    account = make_account(db, alice)
    income = _transaction(db, alice, account=account, booked_on=date(2026, 10, 12))
    _allocate(db, alice, group, income)
    assert _allocation_period_id(db, group, income) is None

    _replace_income(db, alice, income, account, booked_on=date(2026, 9, 10))

    assert _allocation_period_id(db, group, income) == _period_id(db, group)

    _replace_income(db, alice, income, account, booked_on=date(2026, 10, 12))

    assert _allocation_period_id(db, group, income) is None


def test_a_closed_period_freezes_the_allocation_and_its_income(db, alice, group):
    account = make_account(db, alice)
    income = _transaction(db, alice, account=account, booked_on=date(2026, 9, 10))
    _allocate(db, alice, group, income)
    _close_period(db, group)

    with pytest.raises(ConflictError):
        _allocate(db, alice, group, income, "1000")
    with pytest.raises(ConflictError):
        sharing_service.delete_income_allocation(
            db, user_id=alice.id, group_public_id=group.public_id, transaction_public_id=income.public_id)
    with pytest.raises(ConflictError):
        _replace_income(db, alice, income, account, booked_on=date(2026, 9, 11))
    with pytest.raises(ConflictError):
        delete_transaction(db, alice.id, income.public_id)


def _prorata_in_force(db, alice, bob, group, zero_income_policy=None):
    proposed = sharing_service.propose_sharing_terms(
        db, user_id=alice.id, group_public_id=group.public_id, today=TODAY, now=NOW,
        payload=SharingTermsWrite(target_period_public_id=_period_public_id(db, group),
                                  split_mode=SharingSplitMode.INCOME_PRORATA, zero_income_policy=zero_income_policy),
    )
    return sharing_service.vote_on_sharing_terms(
        db, user_id=bob.id, group_public_id=group.public_id, terms_public_id=proposed.pending_terms.public_id,
        payload=SharingTermsVoteWrite(approved=True), today=TODAY, now=NOW,
    )


def _read_group(db, user, group):
    return sharing_service.get_sharing_group(db, user_id=user.id, public_id=group.public_id, today=TODAY)


def test_a_prorata_period_counts_the_incomes_allocated_to_it(db, alice, bob, group):
    _join(db, group, bob)
    _prorata_in_force(db, alice, bob, group)
    assert _read_group(db, alice, group).current_period.prorata_unavailable is True

    _allocate(db, alice, group, _transaction(db, alice, booked_on=date(2026, 9, 10)))

    assert _read_group(db, alice, group).current_period.prorata_unavailable is False


def test_an_income_waiting_for_a_period_is_not_counted(db, alice, bob, group):
    _join(db, group, bob)
    _prorata_in_force(db, alice, bob, group)

    _allocate(db, alice, group, _transaction(db, alice, booked_on=date(2026, 10, 12)))

    assert _read_group(db, alice, group).current_period.prorata_unavailable is True


def _shared_expense(db, user, group, amount, booked_on=date(2026, 9, 12)):
    [created] = create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal(amount), currency="EUR", label="Groceries",
        booked_on=booked_on, account_public_id=make_account(db, user).public_id,
        category_public_id=make_category(db).public_id, sharing_group_public_id=group.public_id,
    )], LOCALE, today=TODAY)
    return created


def _balances(period):
    return {line.user_public_id: line for line in period.balances}


def test_prorata_balances_follow_the_incomes_of_the_period(db, alice, bob, group):
    _join(db, group, bob)
    _prorata_in_force(db, alice, bob, group)
    _allocate(db, alice, group, _transaction(db, alice, amount="3000"), "3000")
    _allocate(db, bob, group, _transaction(db, bob, amount="1000"), "1000")
    _shared_expense(db, alice, group, "100")

    balances = _balances(_read_group(db, alice, group).current_period)

    assert (balances[alice.public_id].due_amount, balances[alice.public_id].net_amount) == (
        Decimal("75"), Decimal("25"))
    assert (balances[bob.public_id].due_amount, balances[bob.public_id].net_amount) == (
        Decimal("25"), Decimal("-25"))


def test_an_income_allocated_later_changes_the_balances_of_its_period(db, alice, bob, group):
    _join(db, group, bob)
    _prorata_in_force(db, alice, bob, group)
    _allocate(db, alice, group, _transaction(db, alice, amount="3000"), "3000")
    _shared_expense(db, alice, group, "100")

    before = _balances(_read_group(db, alice, group).current_period)
    assert (before[alice.public_id].net_amount, before[bob.public_id].net_amount) == (Decimal("0"), Decimal("0"))

    _allocate(db, bob, group, _transaction(db, bob, amount="3000"), "3000")

    after = _balances(_read_group(db, alice, group).current_period)
    assert (after[alice.public_id].net_amount, after[bob.public_id].net_amount) == (Decimal("50"), Decimal("-50"))


def test_a_merged_period_weighs_the_incomes_of_its_whole_range(db, alice, bob, group):
    _join(db, group, bob)
    _prorata_in_force(db, alice, bob, group)
    _allocate(db, alice, group, _transaction(db, alice, amount="3000"), "3000")  # September
    _shared_expense(db, alice, group, "100")  # September

    november = date(2026, 11, 15)
    sharing_service.sync_sharing_periods(db, group_id=group.id, today=november)  # September and October merge
    # Booked in October, allocated once the two periods have merged: they land in the merged period.
    _allocate(db, alice, group, _transaction(db, alice, amount="1000", booked_on=date(2026, 10, 5)), "1000")
    _allocate(db, bob, group, _transaction(db, bob, amount="1000", booked_on=date(2026, 10, 20)), "1000")

    merged = sharing_service.get_sharing_group(
        db, user_id=alice.id, public_id=group.public_id, today=november).open_periods[0]

    assert merged.merged_count == 2
    balances = _balances(merged)
    assert (balances[alice.public_id].due_amount, balances[alice.public_id].net_amount) == (
        Decimal("80"), Decimal("20"))
    assert (balances[bob.public_id].due_amount, balances[bob.public_id].net_amount) == (
        Decimal("20"), Decimal("-20"))


def test_exclude_policy_follows_the_incomes_of_each_period(db, alice, bob, group):
    _join(db, group, bob)
    _prorata_in_force(db, alice, bob, group, SharingZeroIncomePolicy.EXCLUDE)
    _allocate(db, alice, group, _transaction(db, alice))
    _shared_expense(db, alice, group, "100")
    _shared_expense(db, bob, group, "60")

    # Bob has no income in the period: what he paid is left out of the split.
    balances = _balances(_read_group(db, alice, group).current_period)
    assert (balances[alice.public_id].due_amount, balances[alice.public_id].net_amount) == (
        Decimal("100"), Decimal("0"))
    assert (balances[bob.public_id].paid_amount, balances[bob.public_id].net_amount) == (Decimal("0"), Decimal("0"))

    # Once he has an income in the period, his payments count: 160 split in two.
    _allocate(db, bob, group, _transaction(db, bob), "1500")
    balances = _balances(_read_group(db, alice, group).current_period)
    assert (balances[alice.public_id].due_amount, balances[alice.public_id].net_amount) == (
        Decimal("80"), Decimal("20"))
    assert (balances[bob.public_id].paid_amount, balances[bob.public_id].net_amount) == (
        Decimal("60"), Decimal("-20"))
