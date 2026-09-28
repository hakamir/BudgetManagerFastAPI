"""
Characterization tests for the analytics service, on a fixed data set.

Current period: January 2026. Previous period (as computed today): December 2025.

    Expense group "Groceries group"   Groceries   100 (Jan 5), 50 (Jan 20) | 120 (Dec 5)
                                      Restaurant   30 (Jan 10, savings)    |
    Expense group "Rent group"        Rent        800 (Jan 1)              | 800 (Dec 1)
    Income group "Salary group"       Salary     2000 (Jan 1)              | 2000 (Dec 1)
    Transfer checking -> savings      200 (Jan 15), never counted
    Another user's Groceries          999 (Jan 5), never visible
"""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.domain.errors import InvalidInputError, NotFoundError
from app.models import AccountHolder, TransactionKind
from app.models.category import CategoryType
from app.services.analytics import get_category_group_analytics, get_dashboard_analytics
from app.services.transactions import create_transactions
from app.schemas.analytics import AnalyticsGranularity, AnalyticsHighlightType
from app.schemas.transaction import TransactionEntryWrite, TransactionTransferWrite
from tests.factories import make_account, make_category, make_user

LOCALE = "en-US"
JANUARY = (date(2026, 1, 1), date(2026, 1, 31))


def _q(value: Decimal | None) -> Decimal | None:
    return None if value is None else value.quantize(Decimal("0.0001"))


def _book(db, user, account, category, amount, booked_on, kind=TransactionKind.EXPENSE):
    create_transactions(db, user.id, [TransactionEntryWrite(
        kind=kind, amount=Decimal(amount), currency="EUR", label="Entry", booked_on=booked_on,
        account_public_id=account.public_id, category_public_id=category.public_id,
    )], LOCALE)


@pytest.fixture
def data(db):
    user = make_user(db)
    checking = make_account(db, user, label="Checking")
    savings = make_account(db, user, label="Savings")

    groceries = make_category(db, names={LOCALE: "Groceries"})
    restaurant = make_category(db, names={LOCALE: "Restaurant"}, group=groceries.group)
    rent = make_category(db, names={LOCALE: "Rent"})
    salary = make_category(db, category_type=CategoryType.INCOME, names={LOCALE: "Salary"})

    _book(db, user, checking, groceries, "100", date(2026, 1, 5))
    _book(db, user, checking, groceries, "50", date(2026, 1, 20))
    _book(db, user, savings, restaurant, "30", date(2026, 1, 10))
    _book(db, user, checking, rent, "800", date(2026, 1, 1))
    _book(db, user, checking, salary, "2000", date(2026, 1, 1), kind=TransactionKind.INCOME)

    _book(db, user, checking, groceries, "120", date(2025, 12, 5))
    _book(db, user, checking, rent, "800", date(2025, 12, 1))
    _book(db, user, checking, salary, "2000", date(2025, 12, 1), kind=TransactionKind.INCOME)

    create_transactions(db, user.id, [TransactionTransferWrite(
        kind=TransactionKind.TRANSFER, amount=Decimal("200"), currency="EUR", label="Transfer",
        booked_on=date(2026, 1, 15),
        from_account_public_id=checking.public_id, to_account_public_id=savings.public_id,
    )], LOCALE)

    stranger = make_user(db)
    _book(db, stranger, make_account(db, stranger), groceries, "999", date(2026, 1, 5))

    return SimpleNamespace(
        user=user, checking=checking, savings=savings,
        food=groceries.group, housing=rent.group,
        groceries=groceries, restaurant=restaurant,
    )


def _dashboard(db, user, account=None, period=JANUARY):
    return get_dashboard_analytics(
        db, user.id, LOCALE, booked_from=period[0], booked_to=period[1],
        account_public_id=account.public_id if account else None,
    )


def _group_analytics(db, user, group, granularity=AnalyticsGranularity.MONTH):
    return get_category_group_analytics(
        db, user.id, LOCALE, category_group_public_id=group.public_id,
        booked_from=JANUARY[0], booked_to=JANUARY[1], granularity=granularity,
    )


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


def test_dashboard_overview(db, data):
    overview = _dashboard(db, data.user).overview

    assert (overview.income.total, overview.income.transaction_count) == (Decimal("2000"), 1)
    assert overview.income.comparison.previous_total == Decimal("2000")
    assert overview.income.comparison.percentage_change == Decimal("0")

    assert (overview.expenses.total, overview.expenses.transaction_count) == (Decimal("980"), 4)
    assert overview.expenses.average_transaction == Decimal("245")
    assert overview.expenses.median_transaction is None
    assert overview.expenses.comparison.previous_total == Decimal("920")
    assert overview.expenses.comparison.absolute_change == Decimal("60")
    assert _q(overview.expenses.comparison.percentage_change) == Decimal("6.5217")

    assert overview.balance == Decimal("1020")


def test_dashboard_expense_breakdown(db, data):
    expenses = _dashboard(db, data.user).expenses

    assert expenses.total == Decimal("980")
    rent, food = expenses.items  # ordered by total, descending

    assert rent.category_group.public_id == data.housing.public_id
    assert rent.category_group.name == "Rent group"
    assert (rent.total, rent.transaction_count) == (Decimal("800"), 1)
    assert _q(rent.percentage) == Decimal("81.6327")
    assert rent.comparison.absolute_change == Decimal("0")

    assert food.category_group.public_id == data.food.public_id
    assert (food.total, food.transaction_count) == (Decimal("180"), 3)
    assert _q(food.percentage) == Decimal("18.3673")
    assert food.comparison.previous_total == Decimal("120")
    assert food.comparison.percentage_change == Decimal("50")


def test_dashboard_highlights(db, data):
    highlights = {h.type: h for h in _dashboard(db, data.user).highlights}

    assert highlights.keys() == {AnalyticsHighlightType.LARGEST_CATEGORY, AnalyticsHighlightType.LARGEST_INCREASE}
    assert highlights[AnalyticsHighlightType.LARGEST_CATEGORY].category_group.public_id == data.housing.public_id
    assert highlights[AnalyticsHighlightType.LARGEST_CATEGORY].amount == Decimal("800")
    assert highlights[AnalyticsHighlightType.LARGEST_INCREASE].category_group.public_id == data.food.public_id


def test_dashboard_filtered_by_account(db, data):
    dashboard = _dashboard(db, data.user, account=data.savings)

    assert dashboard.overview.expenses.total == Decimal("30")
    assert dashboard.overview.income.total == Decimal("0")
    assert [item.category_group.public_id for item in dashboard.expenses.items] == [data.food.public_id]


def test_dashboard_is_shared_between_account_holders(db, data):
    co_holder = make_user(db)
    data.checking.holders.append(AccountHolder(user_id=co_holder.id))
    db.flush()

    # Only the checking account is shared: the restaurant expense (savings) stays private.
    assert _dashboard(db, co_holder).overview.expenses.total == Decimal("950")


def test_dashboard_empty_period(db, data):
    dashboard = _dashboard(db, data.user, period=(date(2030, 1, 1), date(2030, 1, 31)))

    assert dashboard.overview.expenses.total == Decimal("0")
    assert dashboard.overview.expenses.comparison.percentage_change is None
    assert dashboard.expenses.items == []
    assert dashboard.highlights == []


def test_dashboard_breakdown_skips_groups_active_in_the_previous_period_only(db, data):
    # February 2026 compares with January 4-31: the groceries and restaurant expenses, not the rent of January 1.
    dashboard = _dashboard(db, data.user, period=(date(2026, 2, 1), date(2026, 2, 28)))

    assert dashboard.expenses.items == []
    assert dashboard.overview.expenses.comparison.previous_total == Decimal("180")


def test_dashboard_rejects_inverted_period(db, data):
    with pytest.raises(InvalidInputError):
        _dashboard(db, data.user, period=(JANUARY[1], JANUARY[0]))


def test_dashboard_rejects_foreign_account(db, data):
    with pytest.raises(NotFoundError):
        _dashboard(db, data.user, account=make_account(db, make_user(db)))


# ---------------------------------------------------------------------------
# Category group
# ---------------------------------------------------------------------------


def test_group_summary_and_comparison(db, data):
    analytics = _group_analytics(db, data.user, data.food)

    assert analytics.category_group.name == "Groceries group"
    assert (analytics.summary.total, analytics.summary.transaction_count) == (Decimal("180"), 3)

    stats = analytics.summary.period_stats
    assert (stats.average_period, stats.median_period) == (Decimal("60"), Decimal("50"))
    assert (stats.minimum_period, stats.maximum_period) == (Decimal("30"), Decimal("100"))
    assert analytics.summary.average_transaction == Decimal("60")
    assert analytics.summary.median_transaction == Decimal("50")

    assert analytics.comparison.previous_total == Decimal("120")
    assert analytics.comparison.percentage_change == Decimal("50")


def test_group_categories(db, data):
    groceries, restaurant = _group_analytics(db, data.user, data.food).categories  # ordered by total, descending

    assert (groceries.category.public_id, groceries.category.name) == (data.groceries.public_id, "Groceries")
    assert (groceries.total, groceries.transaction_count) == (Decimal("150"), 2)
    assert groceries.average_transaction == Decimal("75")
    assert _q(groceries.percentage) == Decimal("83.3333")
    assert groceries.comparison.absolute_change == Decimal("30")

    assert restaurant.category.public_id == data.restaurant.public_id
    assert restaurant.total == Decimal("30")
    assert restaurant.comparison.previous_total == Decimal("0")
    assert restaurant.comparison.percentage_change is None


def test_group_monthly_series(db, data):
    analytics = _group_analytics(db, data.user, data.food)

    assert [(p.date, p.amount) for p in analytics.series] == [(date(2026, 1, 1), Decimal("180"))]


def test_group_daily_series_fills_gaps(db, data):
    analytics = _group_analytics(db, data.user, data.food, granularity=AnalyticsGranularity.DAY)
    amounts = {point.date: point.amount for point in analytics.series}

    assert len(analytics.series) == 31
    assert amounts[date(2026, 1, 5)] == Decimal("100")
    assert amounts[date(2026, 1, 10)] == Decimal("30")
    assert amounts[date(2026, 1, 20)] == Decimal("50")
    assert sum(amounts.values()) == Decimal("180")

    groceries = analytics.categories[0]
    assert len(groceries.series) == 31
    assert sum(point.amount for point in groceries.series) == Decimal("150")


def test_group_yearly_comparison_ignores_the_days_between_both_periods(db, data):
    # From January 10th, a year granularity compares with the whole of 2025: the groceries of January 5th fall in
    # neither period.
    analytics = get_category_group_analytics(
        db, data.user.id, LOCALE, category_group_public_id=data.food.public_id,
        booked_from=date(2026, 1, 10), booked_to=JANUARY[1], granularity=AnalyticsGranularity.YEAR,
    )

    assert (analytics.summary.total, analytics.summary.transaction_count) == (Decimal("80"), 2)
    assert analytics.comparison.previous_total == Decimal("120")
    assert [(p.date, p.amount) for p in analytics.series] == [(date(2026, 1, 1), Decimal("80"))]


def test_group_of_another_user_is_not_found(db, data):
    foreign_group = make_category(db, owner=make_user(db)).group

    with pytest.raises(NotFoundError):
        _group_analytics(db, data.user, foreign_group)


def test_group_weekly_series_uses_monday_buckets(db, data):
    # January 1st 2026 is a Thursday; PostgreSQL's date_trunc('week') buckets on Mondays.
    analytics = _group_analytics(db, data.user, data.food, granularity=AnalyticsGranularity.WEEK)
    amounts = {point.date: point.amount for point in analytics.series}

    assert list(amounts) == [date(2025, 12, 29), date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19), date(2026, 1, 26)]
    assert amounts[date(2026, 1, 5)] == Decimal("130")  # 100 on Jan 5 + 30 on Jan 10
    assert amounts[date(2026, 1, 19)] == Decimal("50")
    assert sum(amounts.values()) == Decimal("180")
