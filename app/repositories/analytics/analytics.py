from collections import defaultdict
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.category import CategoryType
from app.repositories.analytics.queries import (
    category_display_query,
    category_group_breakdown_query,
    category_group_display_query,
    category_group_period_stats_query,
    category_group_series_query,
    _fill_series_gaps,
    dashboard_totals_query,
    category_total_query,
    category_breakdown_query
)
from app.repositories.analytics.resolvers import (
    FALLBACK_LOCALE,
    previous_period,
    resolve_category_group,
    validate_period,
    resolve_account_filter
)
from app.schemas.analytics import (
    AnalyticsGranularity,
    AnalyticsComparison,
    AnalyticsHighlight,
    AnalyticsHighlightType,
    AnalyticsPeriod,
    AnalyticsPeriodStats,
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


def _percentage_change(current: Decimal, previous: Decimal) -> Decimal | None:
    """
    Calculate percentage variation from previous to current.

    Returns None when the previous value is zero because the percentage
    variation is undefined in that case.
    """
    if previous == Decimal('0'):
        return None

    return ((current - previous) / previous) * Decimal("100")


def _comparison(current: Decimal, previous: Decimal) -> AnalyticsComparison:
    """Build a normalized period comparison."""
    absolute_change = current - previous

    return AnalyticsComparison(
        previous_total=previous,
        absolute_change=absolute_change,
        percentage_change=_percentage_change(current, previous),
    )


def _summary(total: Decimal, transaction_count: int, previous_total: Decimal) -> AnalyticsSummary:
    """Build a summary from aggregate values."""
    if transaction_count:
        average_transaction = (total / Decimal(transaction_count))
    else:
        average_transaction = Decimal("0")

    return AnalyticsSummary(
        total=total,
        transaction_count=transaction_count,
        average_transaction=average_transaction,
        # The dashboard overview does not currently require a median.
        # It is calculated in detailed category analytics where it provides more analytical value.
        median_transaction=None,
        comparison=_comparison(total, previous_total),
    )





def _load_breakdown(
        db: Session,
        user_id: int,
        start: date,
        end: date,
        previous_start: date,
        previous_end: date,
        category_type: CategoryType,
        locale: str,
        account_id: int | None,
) -> DashboardCategoryBreakdown:
    """
    Build the dashboard category-group breakdown.

    Current and previous period aggregates are loaded separately because
    keeping the SQL straightforward is more valuable here than forcing both
    periods into one complex query.
    """
    current_rows = db.execute(
        category_group_breakdown_query(
            user_id=user_id,
            booked_from=start,
            booked_to=end,
            category_type=category_type,
            account_id=account_id,
        )
    ).all()

    previous_rows = db.execute(
        category_group_breakdown_query(
            user_id=user_id,
            booked_from=previous_start,
            booked_to=previous_end,
            category_type=category_type,
            account_id=account_id,
        )
    ).all()

    previous_by_group = {row.group_id: row for row in previous_rows}

    group_ids = [row.group_id for row in current_rows]

    translations = _load_group_translations(db=db, group_ids=group_ids, locale=locale)

    total = sum((row.total or Decimal("0")for row in current_rows), start=Decimal("0"))

    items: list[CategoryBreakdownItem] = []

    for row in current_rows:
        current_total = row.total or Decimal("0")
        previous_row = previous_by_group.get(row.group_id)

        previous_total = (
            previous_row.total
            if previous_row is not None and previous_row.total is not None
            else Decimal("0")
        )

        percentage = ((current_total / total) * Decimal("100") if total else Decimal("0"))

        items.append(
            CategoryBreakdownItem(
                category_group=CategoryGroupRef(
                    public_id=row.group_public_id,
                    name=translations[row.group_id],
                ),
                total=current_total,
                percentage=percentage,
                transaction_count=int(
                    row.transaction_count or 0
                ),
                comparison=_comparison(
                    current_total,
                    previous_total,
                ),
            )
        )

    return DashboardCategoryBreakdown(total=total, items=items)


def _load_translations(
        db: Session,
        query,
        id_field: str,
        locale: str,
        *,
        with_public_id: bool = False,
) -> dict:
    """
    Resolve translation with locale fallback.

    Generic for groups and categories: `query` must return rows
    with `<id_field>`, `locale`, `name`, and `public_id` if with_public_id.
    """
    rows = db.execute(query).all()
    grouped: dict[int, dict[str, tuple]] = defaultdict(dict)

    for row in rows:
        key = getattr(row, id_field)
        grouped[key][row.locale] = (row.public_id, row.name) if with_public_id else row.name

    return {
        key: values.get(locale) or values.get(FALLBACK_LOCALE)
        for key, values in grouped.items()
    }


def _load_group_translations(db: Session, group_ids: list[int], locale: str) -> dict[int, str]:
    if not group_ids:
        return {}
    query = category_group_display_query(group_ids, locale, FALLBACK_LOCALE)
    return _load_translations(db, query, "group_id", locale)


def _load_category_translations(db: Session, category_ids: list[int], locale: str) -> dict[int, CategoryRef]:
    if not category_ids:
        return {}
    query = category_display_query(category_ids, locale, FALLBACK_LOCALE)
    raw = _load_translations(db, query, "category_id", locale, with_public_id=True)
    return {
        category_id: CategoryRef(public_id=public_id, name=name)
        for category_id, (public_id, name) in raw.items()
        if name  # ignore les entrées sans traduction résolue
    }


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
    validate_period(booked_from, booked_to)
    account_id = resolve_account_filter(db, user_id, account_public_id)

    previous_start, previous_end = previous_period(booked_from, booked_to)

    rows = {
        row.category_type: row
        for row in db.execute(
            dashboard_totals_query(
                user_id=user_id,
                previous_start=previous_start,
                current_end=booked_to,
                current_start=booked_from,
                account_id=account_id,
            )
        ).all()
    }
    income_row = rows.get(CategoryType.INCOME)
    expense_row = rows.get(CategoryType.EXPENSE)

    expenses = _load_breakdown(db=db, user_id=user_id, start=booked_from, end=booked_to,
                               previous_start=previous_start, previous_end=previous_end,
                               category_type=CategoryType.EXPENSE, locale=locale, account_id=account_id)
    income = _load_breakdown(db=db, user_id=user_id, start=booked_from, end=booked_to,
                             previous_start=previous_start, previous_end=previous_end,
                             category_type=CategoryType.INCOME, locale=locale, account_id=account_id)

    income_summary = _summary(
        total=income_row.current_total if income_row else Decimal("0"),
        transaction_count=income_row.current_count if income_row else 0,
        previous_total=income_row.previous_total if income_row else Decimal("0"),
    )
    expense_summary = _summary(
        total=expense_row.current_total if expense_row else Decimal("0"),
        transaction_count=expense_row.current_count if expense_row else 0,
        previous_total=expense_row.previous_total if expense_row else Decimal("0"),
    )

    highlights = _build_highlights(
        expenses=expenses,
    )

    return DashboardAnalyticsResponse(
        period=AnalyticsPeriod(
            start=booked_from,
            end=booked_to,
        ),
        overview=DashboardOverview(
            income=income_summary,
            expenses=expense_summary,
            balance=income.total - expenses.total,
        ),
        expenses=expenses,
        income=income,
        highlights=highlights,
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


def get_category_group_analytics(
        db: Session,
        user_id: int,
        locale: str,
        category_group_public_id: UUID,
        booked_from: date,
        booked_to: date,
        granularity: AnalyticsGranularity,
) -> CategoryGroupAnalyticsResponse:
    """Build the detailed analytics page for one category group."""
    validate_period(booked_from, booked_to, granularity)

    group = resolve_category_group(db=db, user_id=user_id, category_group_public_id=category_group_public_id)

    previous_start, previous_end = previous_period(booked_from, booked_to, granularity)

    # ---------------------------------------------------------------------
    # Current / previous group totals
    # ---------------------------------------------------------------------

    current_total, current_count = _load_total_for_group(
        db=db,
        user_id=user_id,
        start=booked_from,
        end=booked_to,
        category_group_id=group.id,
    )

    previous_total, _ = _load_total_for_group(
        db=db,
        user_id=user_id,
        start=previous_start,
        end=previous_end,
        category_group_id=group.id,
    )

    # ---------------------------------------------------------------------
    # Transaction-level statistics
    # ---------------------------------------------------------------------

    stats_row = db.execute(
        category_group_period_stats_query(
            user_id=user_id,
            booked_from=booked_from,
            booked_to=booked_to,
            category_group_id=group.id,
        )
    ).one()

    # ---------------------------------------------------------------------
    # Group series
    # ---------------------------------------------------------------------

    series_rows = db.execute(
        category_group_series_query(
            user_id=user_id,
            booked_from=booked_from,
            booked_to=booked_to,
            granularity=granularity,
            category_group_id=group.id,
        )
    ).all()

    series = _fill_series_gaps(
        rows=series_rows,
        start=booked_from,
        end=booked_to,
        granularity=granularity,
    )

    # ---------------------------------------------------------------------
    # Category details
    # ---------------------------------------------------------------------

    category_rows = db.execute(
        category_breakdown_query(
            user_id=user_id,
            booked_from=booked_from,
            booked_to=booked_to,
            category_group_id=group.id,
            granularity=granularity,
        )
    ).all()

    category_ids = sorted({row.category_id for row in category_rows})

    category_refs = _load_category_translations(db=db, category_ids=category_ids, locale=locale)

    grouped_rows: dict[int, list] = defaultdict(list)

    for row in category_rows:
        grouped_rows[row.category_id].append(row)

    category_details: list[CategoryAnalyticsDetail] = []

    previous_category_totals = {
        row.category_id: row.amount or Decimal("0") for row in db.execute(
            category_breakdown_query(
                user_id=user_id,
                booked_from=previous_start,
                booked_to=previous_end,
                category_group_id=group.id,
            )
        ).all()
    }

    for category_id, rows in grouped_rows.items():
        category_ref = category_refs.get(category_id)

        if category_ref is None:
            continue

        total = sum((row.amount or Decimal("0") for row in rows), start=Decimal("0"))

        # Each row represents a temporal bucket, distinct for a given category, so transaction_count by bucket can be summed without double counting.
        transaction_count = sum(int(row.transaction_count or 0) for row in rows)

        average_transaction = (total / Decimal(transaction_count) if transaction_count else Decimal("0"))

        percentage = ((total / current_total) * Decimal("100") if current_total else Decimal("0"))

        category_details.append(
            CategoryAnalyticsDetail(
                category=category_ref,
                total=total,
                percentage=percentage,
                transaction_count=transaction_count,
                average_transaction=average_transaction,
                median_transaction=None,
                comparison=_comparison(
                    total,
                    previous_category_totals.get(category_id, Decimal("0")),
                ),
                series=_fill_series_gaps(rows, booked_from, booked_to, granularity),
            )
        )

    category_details.sort(
        key=lambda category: category.total,
        reverse=True,
    )

    summary = CategoryAnalyticsSummary(
        total=current_total,
        transaction_count=current_count,
        average_transaction=(
            Decimal(stats_row.average_period or 0)
        ),
        median_transaction=(
            Decimal(str(stats_row.median_period))
            if stats_row.median_period is not None else None
        ),
        period_stats=AnalyticsPeriodStats(
            average_period=(
                Decimal(stats_row.average_period or 0)
            ),
            median_period=(
                Decimal(str(stats_row.median_period))
                if stats_row.median_period is not None
                else None
            ),
            minimum_period=(
                Decimal(stats_row.minimum_period or 0)
            ),
            maximum_period=(
                Decimal(stats_row.maximum_period or 0)
            ),
        ),
    )

    return CategoryGroupAnalyticsResponse(
        category_group=CategoryGroupRef(
            public_id=group.public_id,
            name=_load_single_group_name(
                db=db,
                group_id=group.id,
                locale=locale,
            ),
        ),
        period=AnalyticsPeriod(
            start=booked_from,
            end=booked_to,
        ),
        summary=summary,
        comparison=_comparison(
            current_total,
            previous_total,
        ),
        series=series,
        categories=category_details,
    )


def _load_total_for_group(
        db: Session,
        user_id: int,
        start: date,
        end: date,
        category_group_id: int,
) -> tuple[Decimal, int]:
    row = db.execute(
        category_total_query(
            user_id=user_id, booked_from=start, booked_to=end,
            category_group_id=category_group_id,
        )
    ).one()
    return row.total or Decimal("0"), int(row.transaction_count or 0)


def _load_single_group_name(db: Session, group_id: int, locale: str) -> str:
    """Resolve a single category-group display name."""
    translations = _load_group_translations(db=db, group_ids=[group_id], locale=locale)
    return translations.get(group_id, "")
