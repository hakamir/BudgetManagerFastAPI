from collections import defaultdict
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.category import CategoryType

import app.domain.analytics_math as analytics_math_domain
from app.domain.periods import AnalyticsGranularity, ComparedPeriods
import app.domain.periods as periods_repo

import app.repositories.analytics as analytics_repo
import app.repositories.accounts as accounts_repo
import app.repositories.categories as categories_repo
from app.repositories.analytics import CategoryBucketRow, GroupBreakdownRow, PeriodTotals

from app.schemas.analytics import (
    AnalyticsComparison,
    AnalyticsHighlight,
    AnalyticsHighlightType,
    AnalyticsPeriod,
    AnalyticsPeriodStats,
    AnalyticsSeriesPoint,
    AnalyticsSummary,
    CategoryAnalyticsDetail,
    CategoryAnalyticsSummary,
    CategoryBreakdownItem,
    CategoryGroupAnalyticsResponse,
    CategoryGroupRef,
    CategoryRef,
    DashboardAnalyticsResponse,
    DashboardCategoryBreakdown,
    DashboardOverview,
)


def _comparison(current: Decimal, previous: Decimal) -> AnalyticsComparison:
    """Build a normalized period comparison."""
    absolute_change = current - previous

    return AnalyticsComparison(
        previous_total=previous,
        absolute_change=absolute_change,
        percentage_change=analytics_math_domain.percentage_change(current, previous),
    )


def _summary(totals: PeriodTotals) -> AnalyticsSummary:
    """Build a summary from aggregate values."""
    return AnalyticsSummary(
        total=totals.current_total,
        transaction_count=totals.current_count,
        average_transaction=analytics_math_domain.average(totals.current_total, totals.current_count),
        # The dashboard overview does not currently require a median.
        # It is calculated in detailed category analytics where it provides more analytical value.
        median_transaction=None,
        comparison=_comparison(totals.current_total, totals.previous_total),
    )


def _series(
        amounts: Mapping[date, Decimal], start: date, end: date, granularity: AnalyticsGranularity,
) -> list[AnalyticsSeriesPoint]:
    """Series points for `amounts` by bucket, with the buckets without transaction set to zero."""
    return [AnalyticsSeriesPoint(date=bucket, amount=amount) for bucket, amount in periods_repo.fill_series(amounts, start, end, granularity)]


def _breakdown(rows: list[GroupBreakdownRow], group_names: dict[int, str]) -> DashboardCategoryBreakdown:
    """Dashboard breakdown of one category type from its rows already ordered by the current total."""
    total = sum((row.totals.current_total for row in rows), start=Decimal("0"))

    return DashboardCategoryBreakdown(
        total=total,
        items=[
            CategoryBreakdownItem(
                category_group=CategoryGroupRef(public_id=row.group_public_id, name=group_names[row.group_id]),
                total=row.totals.current_total,
                percentage=analytics_math_domain.share(row.totals.current_total, total),
                transaction_count=row.totals.current_count,
                comparison=_comparison(row.totals.current_total, row.totals.previous_total),
            )
            for row in rows
        ],
    )


def get_dashboard_analytics(
        db: Session,
        user_id: int,
        locale: str,
        booked_from: date,
        booked_to: date,
        account_public_id: UUID | None = None,
) -> DashboardAnalyticsResponse:
    """
    Build the main analytics dashboard.

    The dashboard deliberately contains aggregated information only:
    no category time series are generated here.
    """
    periods_repo.ensure_valid_period(booked_from, booked_to)
    # A supplied but inaccessible account is reported as not found rather than silently ignored.
    account_id = accounts_repo.get_accessible_account(db, user_id, account_public_id).id if account_public_id else None

    periods = periods_repo.compared_periods(booked_from, booked_to)

    totals = analytics_repo.load_totals_by_type(db, user_id, periods, account_id)
    groups = analytics_repo.load_group_breakdown(db, user_id, periods, account_id)
    group_names = analytics_repo.load_group_names(db, [row.group_id for row in groups], locale)

    expenses = _breakdown([row for row in groups if row.category_type == CategoryType.EXPENSE], group_names)
    income = _breakdown([row for row in groups if row.category_type == CategoryType.INCOME], group_names)

    return DashboardAnalyticsResponse(
        period=AnalyticsPeriod(start=booked_from, end=booked_to),
        overview=DashboardOverview(
            income=_summary(totals.get(CategoryType.INCOME, PeriodTotals())),
            expenses=_summary(totals.get(CategoryType.EXPENSE, PeriodTotals())),
            balance=income.total - expenses.total,
        ),
        expenses=expenses,
        income=income,
        highlights=_build_highlights(expenses=expenses),
    )


def _build_highlights(expenses: DashboardCategoryBreakdown) -> list[AnalyticsHighlight]:
    """
    Build deterministic dashboard highlights from already aggregated data.

    More advanced anomaly/recurrent-expense detection is deliberately left
    out until the application has the corresponding business rules.
    """
    highlights: list[AnalyticsHighlight] = []

    if expenses.items:
        largest_category = max(expenses.items, key=lambda item: item.total)

        highlights.append(
            AnalyticsHighlight(
                type=AnalyticsHighlightType.LARGEST_CATEGORY,
                category_group=largest_category.category_group,
                amount=largest_category.total,
            )
        )

        increases = [item for item in expenses.items if item.comparison.absolute_change > 0]

        if increases:
            largest_increase = max(increases, key=lambda item: item.comparison.absolute_change)

            highlights.append(
                AnalyticsHighlight(
                    type=AnalyticsHighlightType.LARGEST_INCREASE,
                    category_group=largest_increase.category_group,
                    amount=largest_increase.total,
                    comparison=largest_increase.comparison,
                )
            )

        decreases = [item for item in expenses.items if item.comparison.absolute_change < 0]

        if decreases:
            largest_decrease = min(decreases, key=lambda item: item.comparison.absolute_change)

            highlights.append(
                AnalyticsHighlight(
                    type=AnalyticsHighlightType.LARGEST_DECREASE,
                    category_group=largest_decrease.category_group,
                    amount=largest_decrease.total,
                    comparison=largest_decrease.comparison,
                )
            )

    return highlights


def _category_detail(
        category: CategoryRef,
        rows: list[CategoryBucketRow],
        previous_total: Decimal,
        group_total: Decimal,
        periods: ComparedPeriods,
        granularity: AnalyticsGranularity,
) -> CategoryAnalyticsDetail:
    """Detail of one category, from its rows of the current period (one per bucket)."""
    total = sum((row.amount for row in rows), start=Decimal("0"))
    # A transaction falls in a single bucket: counts by bucket add up without double counting.
    transaction_count = sum(row.transaction_count for row in rows)

    return CategoryAnalyticsDetail(
        category=category,
        total=total,
        percentage=analytics_math_domain.share(total, group_total),
        transaction_count=transaction_count,
        average_transaction=analytics_math_domain.average(total, transaction_count),
        median_transaction=None,
        comparison=_comparison(total, previous_total),
        series=_series({row.bucket: row.amount for row in rows}, periods.current_start, periods.current_end,
                       granularity),
    )


def get_category_group_analytics(
        db: Session,
        user_id: int,
        locale: str,
        category_group_public_id: UUID,
        booked_from: date,
        booked_to: date,
        granularity: AnalyticsGranularity,
) -> CategoryGroupAnalyticsResponse:
    """
    Build the detailed analytics page for one category group.

    Totals, comparison, and series of the group and of its categories all derive
    from the per-category, per-bucket rows; only the per-transaction statistics
    (median) need a query of their own.
    """
    periods_repo.ensure_valid_period(booked_from, booked_to, granularity)

    group = categories_repo.get_accessible_category_group(db, user_id, category_group_public_id)
    periods = periods_repo.compared_periods(booked_from, booked_to, granularity)

    buckets = analytics_repo.load_category_buckets(db, user_id, periods, group.id, granularity)
    stats = analytics_repo.load_transaction_stats(db, user_id, booked_from, booked_to, group.id)
    previous_by_category = buckets.previous_totals

    group_series: dict[date, Decimal] = defaultdict(Decimal)
    rows_by_category: dict[int, list[CategoryBucketRow]] = defaultdict(list)
    for row in buckets.current:
        group_series[row.bucket] += row.amount
        rows_by_category[row.category_id].append(row)

    current_total = sum(group_series.values(), start=Decimal("0"))
    previous_total = sum(previous_by_category.values(), start=Decimal("0"))

    category_names = analytics_repo.load_category_names(db, list(rows_by_category), locale)
    categories = [
        _category_detail(
            CategoryRef(public_id=category_names[category_id][0], name=category_names[category_id][1]),
            category_rows, previous_by_category.get(category_id, Decimal("0")), current_total, periods, granularity,
        )
        for category_id, category_rows in rows_by_category.items()
        # A category translated in neither locale is left out of the details, not of the group totals.
        if category_id in category_names
    ]
    categories.sort(key=lambda category: category.total, reverse=True)

    return CategoryGroupAnalyticsResponse(
        category_group=CategoryGroupRef(
            public_id=group.public_id,
            name=analytics_repo.load_group_names(db, [group.id], locale).get(group.id, ""),
        ),
        period=AnalyticsPeriod(start=booked_from, end=booked_to),
        summary=CategoryAnalyticsSummary(
            total=current_total,
            transaction_count=stats.transaction_count,
            average_transaction=stats.average,
            median_transaction=stats.median,
            period_stats=AnalyticsPeriodStats(
                average_period=stats.average,
                median_period=stats.median,
                minimum_period=stats.minimum,
                maximum_period=stats.maximum,
            ),
        ),
        comparison=_comparison(current_total, previous_total),
        series=_series(group_series, booked_from, booked_to, granularity),
        categories=categories,
    )
