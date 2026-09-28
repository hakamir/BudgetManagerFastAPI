from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Date, and_, case, cast, distinct, func, select, or_, Numeric, true
from sqlalchemy.orm import Session, aliased

from app.models import (
    Category,
    CategoryGroup,
    CategoryGroupTranslation,
    CategoryTranslation,
    Posting,
    Transaction,
)
from app.models.category import CategoryType
from app.models.transaction import TransactionKind
from app.domain.i18n import localized, lookup_locales
from app.repositories.access import can_access_category_group, can_access_transaction
from app.domain.periods import AnalyticsGranularity, ComparedPeriods


@dataclass(frozen=True)
class PeriodTotals:
    """Aggregates of a period and of the previous one."""
    current_total: Decimal = Decimal("0")
    previous_total: Decimal = Decimal("0")
    current_count: int = 0


@dataclass(frozen=True)
class GroupBreakdownRow:
    group_id: int
    group_public_id: UUID
    category_type: CategoryType
    totals: PeriodTotals


@dataclass(frozen=True)
class CategoryBucketRow:
    """A category's aggregate over one bucket of the current period."""
    category_id: int
    bucket: date
    amount: Decimal
    transaction_count: int


@dataclass(frozen=True)
class CategoryBuckets:
    current: list[CategoryBucketRow]
    previous_totals: dict[int, Decimal]  # category id -> total of the previous period


@dataclass(frozen=True)
class TransactionStats:
    """Statistics of the per-transaction amounts of a period."""
    transaction_count: int
    average: Decimal
    median: Decimal | None
    minimum: Decimal
    maximum: Decimal


def _bucket_expr(granularity: AnalyticsGranularity):
    """
    Build the SQL expression used to group transactions into time buckets.

    The enum is controlled by the application, so only known PostgreSQL
    date_trunc values can reach this expression.
    """
    return cast(func.date_trunc(granularity.value, Transaction.booked_on), Date)


def _display_amount_expr():
    """
    Return category posting amounts using the natural financial sign.

    Posting convention:
        expense:
            account = -50
            category = +50

        income:
            account = +100
            category = -100

    Analytics should expose both as positive amounts.
    """
    return case((CategoryGroup.type == CategoryType.INCOME, -Posting.amount,), else_=Posting.amount)


def _analytics_base(
        user_id: int,
        booked_from: date,
        booked_to: date,
        *,
        category_group_id: int | None = None,
        account_id: int | None = None,
):
    """
    Base select shared by all category-based analytics.

    Apply : joins, account access, group ownership, coherence
    type/kind, optional account filter, optional group filter.
    The caller adds their own .add_columns()/.group_by().
    """
    query = (
        select()
        .select_from(Posting)
        .join(Transaction, Transaction.id == Posting.transaction_id)
        .join(Category, Category.id == Posting.category_id)
        .join(CategoryGroup, CategoryGroup.id == Category.group_id)
        .where(
            Posting.category_id.is_not(None),
            Transaction.booked_on >= booked_from,
            Transaction.booked_on <= booked_to,
            _account_filter_expr(account_id),
            can_access_transaction(user_id),
            can_access_category_group(user_id),
            or_(
                and_(CategoryGroup.type == CategoryType.EXPENSE, Transaction.kind == TransactionKind.EXPENSE),
                and_(CategoryGroup.type == CategoryType.INCOME, Transaction.kind == TransactionKind.INCOME),
            ),
        )
    )

    if category_group_id is not None:
        query = query.where(CategoryGroup.id == category_group_id)

    return query


def _compared_base(user_id: int, periods: ComparedPeriods, **filters):
    """
    Analytics base over both periods at once, so each query aggregates them in
    the same scan (split with _is_current). The days between them, if any, are
    excluded.
    """
    return _analytics_base(user_id, periods.previous_start, periods.current_end, **filters).where(
        or_(Transaction.booked_on >= periods.current_start, Transaction.booked_on <= periods.previous_end),
    )


def _is_current(periods: ComparedPeriods):
    """Within a _compared_base query: the row belongs to the current period, else to the previous one."""
    return Transaction.booked_on >= periods.current_start


def _account_filter_expr(account_id: int | None):
    """
    Restrict to transactions whose account leg is `account_id` (no-op if None).

    The outer query already selects from Posting (the category leg): the account
    leg must be an alias, otherwise the EXISTS is auto-correlated with the outer
    Posting and left without any FROM clause.
    """
    if account_id is None:
        return true()

    account_posting = aliased(Posting, name="filter_account_posting")

    return (
        select(account_posting.id)
        .where(
            account_posting.transaction_id == Transaction.id,
            account_posting.account_id == account_id,
        )
        .exists()
    )


def _period_split_columns(periods: ComparedPeriods):
    """(current_total, previous_total, current_count) of a _compared_base query."""
    amount = _display_amount_expr()
    is_current = _is_current(periods)

    return (
        func.coalesce(func.sum(case((is_current, amount), else_=0)), 0).label("current_total"),
        func.coalesce(func.sum(case((~is_current, amount), else_=0)), 0).label("previous_total"),
        func.count(distinct(case((is_current, Posting.transaction_id), else_=None))).label("current_count"),
    )


def _period_totals(row) -> PeriodTotals:
    return PeriodTotals(current_total=row.current_total, previous_total=row.previous_total,
                        current_count=row.current_count)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------


def load_totals_by_type(
        db: Session,
        user_id: int,
        periods: ComparedPeriods,
        account_id: int | None,
) -> dict[CategoryType, PeriodTotals]:
    """Income and expense totals of both periods; a type without any posting is absent."""
    rows = db.execute(
        _compared_base(user_id, periods, account_id=account_id)
        .add_columns(CategoryGroup.type.label("category_type"), *_period_split_columns(periods))
        .group_by(CategoryGroup.type)
    ).all()

    return {row.category_type: _period_totals(row) for row in rows}


def load_group_breakdown(
        db: Session,
        user_id: int,
        periods: ComparedPeriods,
        account_id: int | None,
) -> list[GroupBreakdownRow]:
    """
    Groups of both types with transactions in the current period, with their
    totals of both periods, largest current total first.
    """
    current_total, previous_total, current_count = _period_split_columns(periods)

    rows = db.execute(
        _compared_base(user_id, periods, account_id=account_id)
        .add_columns(
            CategoryGroup.id.label("group_id"),
            CategoryGroup.public_id.label("group_public_id"),
            CategoryGroup.type.label("category_type"),
            current_total, previous_total, current_count,
        )
        .group_by(CategoryGroup.id, CategoryGroup.public_id, CategoryGroup.type)
        # A group active in the previous period only has nothing to show.
        .having(current_count > 0)
        .order_by(current_total.desc(), CategoryGroup.id)
    ).all()

    return [
        GroupBreakdownRow(
            group_id=row.group_id, group_public_id=row.group_public_id, category_type=row.category_type,
            totals=_period_totals(row),
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------
# Category group page
# ---------------------------------------------------------------------------


def load_category_buckets(
        db: Session,
        user_id: int,
        periods: ComparedPeriods,
        category_group_id: int,
        granularity: AnalyticsGranularity,
) -> CategoryBuckets:
    """
    For each category of the group: its aggregates per bucket of the current
    period, and its total of the previous period. Everything the page shows per
    category, per bucket or for the whole group derives from them: one query
    instead of one per view (the previous period is the NULL bucket).
    """
    bucket = case((_is_current(periods), _bucket_expr(granularity)), else_=None).label("bucket")

    rows = db.execute(
        _compared_base(user_id, periods, category_group_id=category_group_id)
        .add_columns(
            Category.id.label("category_id"),
            bucket,
            func.sum(_display_amount_expr()).label("amount"),
            func.count(distinct(Posting.transaction_id)).label("transaction_count"),
        )
        .group_by(Category.id, bucket)
        .order_by(Category.id, bucket)
    ).all()

    return CategoryBuckets(
        current=[
            CategoryBucketRow(category_id=row.category_id, bucket=row.bucket, amount=row.amount,
                              transaction_count=row.transaction_count)
            for row in rows if row.bucket is not None
        ],
        previous_totals={row.category_id: row.amount for row in rows if row.bucket is None},
    )


def load_transaction_stats(
        db: Session,
        user_id: int,
        booked_from: date,
        booked_to: date,
        category_group_id: int,
) -> TransactionStats:
    """
    Count, average, median (PostgreSQL percentile_cont), minimum and maximum of
    the group's transactions over the period.

    A transaction can contain several category postings: they are first summed
    per transaction.
    """
    per_transaction = (
        _analytics_base(user_id, booked_from, booked_to, category_group_id=category_group_id)
        .add_columns(func.sum(_display_amount_expr()).label("amount"))
        .group_by(Posting.transaction_id)
        .subquery()
    )

    row = db.execute(
        select(
            func.count().label("transaction_count"),
            func.coalesce(func.avg(per_transaction.c.amount), 0).label("average"),
            func.percentile_cont(0.5).within_group(per_transaction.c.amount).cast(Numeric).label("median"),
            func.coalesce(func.min(per_transaction.c.amount), 0).label("minimum"),
            func.coalesce(func.max(per_transaction.c.amount), 0).label("maximum"),
        )
    ).one()

    return TransactionStats(transaction_count=row.transaction_count, average=row.average, median=row.median,
                            minimum=row.minimum, maximum=row.maximum)


# ---------------------------------------------------------------------------
# Display names
# ---------------------------------------------------------------------------


def _select_category_translations(category_ids: list[int], locale: str):
    return (
        select(
            Category.id.label("category_id"),
            Category.public_id.label("public_id"),
            CategoryTranslation.locale,
            CategoryTranslation.name,
        )
        .join(CategoryTranslation, CategoryTranslation.category_id == Category.id)
        .where(Category.id.in_(category_ids), CategoryTranslation.locale.in_(lookup_locales(locale)))
    )


def _select_group_translations(category_group_ids: list[int], locale: str):
    return (
        select(
            CategoryGroup.id.label("group_id"),
            CategoryGroupTranslation.locale,
            CategoryGroupTranslation.name,
        )
        .join(CategoryGroupTranslation, CategoryGroupTranslation.group_id == CategoryGroup.id)
        .where(CategoryGroup.id.in_(category_group_ids), CategoryGroupTranslation.locale.in_(lookup_locales(locale)))
    )


def _localized_rows(db: Session, query, id_field: str, locale: str, value) -> dict:
    """{id: value(row)} for the row in `locale`, else in the fallback locale."""
    by_id: dict[int, dict] = defaultdict(dict)

    for row in db.execute(query).all():
        by_id[getattr(row, id_field)][row.locale] = value(row)

    return {key: localized(values, locale) for key, values in by_id.items()}


def load_group_names(db: Session, group_ids: list[int], locale: str) -> dict[int, str]:
    """Display name of each group; groups translated in neither locale are absent."""
    if not group_ids:
        return {}

    return _localized_rows(db, _select_group_translations(group_ids, locale), "group_id", locale, lambda row: row.name)


def load_category_names(db: Session, category_ids: list[int], locale: str) -> dict[int, tuple[UUID, str]]:
    """(public_id, display name) of each category; categories translated in neither locale are absent."""
    if not category_ids:
        return {}

    return _localized_rows(
        db, _select_category_translations(category_ids, locale), "category_id", locale,
        lambda row: (row.public_id, row.name),
    )
