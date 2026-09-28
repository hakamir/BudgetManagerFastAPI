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
    Posting,
    Transaction,
)
from app.models.category import CategoryType
from app.models.transaction import TransactionKind
from app.domain.i18n import localized, lookup_locales
from app.repositories.access import can_access_category_group, can_access_transaction
from app.domain.periods import AnalyticsGranularity


def _bucket_expr(granularity: AnalyticsGranularity):
    """
    Build the SQL expression used to group transactions into time buckets.

    The enum is controlled by the application, so only known PostgreSQL
    date_trunc values can reach this expression.
    """
    return cast(func.date_trunc(granularity.value, Transaction.booked_on), Date).label("bucket")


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
        category_type: CategoryType | None = None,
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

    if category_type is not None:
        query = query.where(CategoryGroup.type == category_type)

    if category_group_id is not None:
        query = query.where(CategoryGroup.id == category_group_id)

    return query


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


def _period_split_columns(current_start: date):
    """
    (current_total, previous_total, current_count) for a query spanning the
    previous period then the current one, split on `current_start`: both periods
    are aggregated in the same scan instead of one query each.
    """
    amount = _display_amount_expr()
    is_current = Transaction.booked_on >= current_start

    return (
        func.coalesce(func.sum(case((is_current, amount), else_=0)), 0).label("current_total"),
        func.coalesce(func.sum(case((~is_current, amount), else_=0)), 0).label("previous_total"),
        func.count(distinct(case((is_current, Posting.transaction_id), else_=None))).label("current_count"),
    )


def _period_totals(row) -> PeriodTotals:
    return PeriodTotals(current_total=row.current_total, previous_total=row.previous_total,
                        current_count=row.current_count)


def load_totals_by_type(
        db: Session,
        user_id: int,
        *,
        previous_start: date,
        current_start: date,
        current_end: date,
        account_id: int | None,
) -> dict[CategoryType, PeriodTotals]:
    """Income and expense totals of both periods; a type without any posting is absent."""
    rows = db.execute(
        _analytics_base(user_id, previous_start, current_end, account_id=account_id)
        .add_columns(CategoryGroup.type.label("category_type"), *_period_split_columns(current_start))
        .group_by(CategoryGroup.type)
    ).all()

    return {row.category_type: _period_totals(row) for row in rows}


def load_group_breakdown(
        db: Session,
        user_id: int,
        *,
        previous_start: date,
        current_start: date,
        current_end: date,
        account_id: int | None,
) -> list[GroupBreakdownRow]:
    """
    Groups of both types with transactions in the current period, with their
    totals of both periods, largest current total first.
    """
    current_total, previous_total, current_count = _period_split_columns(current_start)

    rows = db.execute(
        _analytics_base(user_id, previous_start, current_end, account_id=account_id)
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


def select_totals(
        user_id: int,
        booked_from: date,
        booked_to: date,
        *,
        category_type: CategoryType | None = None,
        category_group_id: int | None = None,
        account_id: int | None = None,
):
    """
    Total+number of distinct transactions.

    Filter by category_type (all income from the dashboard, for example) OR by category_group_id
    (total from a specific group). At least one of these filters must be provided.
    """
    amount = _display_amount_expr()

    return (
        _analytics_base(
            user_id=user_id,
            booked_from=booked_from,
            booked_to=booked_to,
            category_type=category_type,
            category_group_id=category_group_id,
            account_id=account_id,
        )
        .add_columns(
            func.coalesce(func.sum(amount), 0).label("total"),
            func.count(distinct(Posting.transaction_id)).label("transaction_count")
        )
    )


def select_category_breakdown(
        user_id: int,
        booked_from: date,
        booked_to: date,
        category_group_id: int,
        *,
        granularity: AnalyticsGranularity | None = None,
):
    """
    Aggregate categories from a group.

    Without granularity: total from category (period compare)
    With granularity: total from category AND by bucket temporal
    """
    amount = _display_amount_expr()

    columns = [
        Category.id.label("category_id"),
        Category.public_id.label("category_public_id"),
        func.sum(amount).label("amount"),
        func.count(distinct(Posting.transaction_id)).label("transaction_count"),
    ]
    group_by: list = [Category.id, Category.public_id]

    if granularity is not None:
        bucket = _bucket_expr(granularity)
        columns.append(bucket)
        group_by.append(bucket)

    query = (
        _analytics_base(user_id, booked_from, booked_to, category_group_id=category_group_id)
        .add_columns(*columns)
        .group_by(*group_by)
        .order_by(*group_by)
    )

    return query


def _select_group_transaction_amounts(
        user_id: int,
        booked_from: date,
        booked_to: date,
        category_group_id: int,
):
    """
    Return one aggregated amount per transaction for a category group.

    This is used to calculate average and median transaction amounts.

    A transaction can contain several category postings; therefore, we first
    aggregate postings by transaction.
    """
    amount = _display_amount_expr()

    return (
        _analytics_base(user_id, booked_from, booked_to, category_group_id=category_group_id)
        .add_columns(
            Posting.transaction_id.label("transaction_id"),
            func.sum(amount).label("amount"),
        )
        .group_by(Posting.transaction_id)
    )


def select_group_transaction_stats(
        user_id: int,
        booked_from: date,
        booked_to: date,
        category_group_id: int,
):
    """
    Calculate period-level statistics for a category group.

    The median is calculated by PostgreSQL using percentile_cont.
    """
    transaction_values = _select_group_transaction_amounts(
        user_id=user_id,
        booked_from=booked_from,
        booked_to=booked_to,
        category_group_id=category_group_id,
    ).subquery()

    return select(
        func.coalesce(func.avg(transaction_values.c.amount), 0).label("average_period"),
        func.percentile_cont(0.5)
        .within_group(transaction_values.c.amount)
        .cast(Numeric)
        .label("median_period"),
        func.coalesce(func.min(transaction_values.c.amount), 0).label("minimum_period"),
        func.coalesce(func.max(transaction_values.c.amount), 0).label("maximum_period"),
    )


def select_group_series(
        user_id: int,
        booked_from: date,
        booked_to: date,
        granularity: AnalyticsGranularity,
        category_group_id: int,
):
    """
    Return a time series for one category group.
    """
    bucket = _bucket_expr(granularity)
    amount = _display_amount_expr()

    return (
        _analytics_base(user_id, booked_from, booked_to, category_group_id=category_group_id)
        .add_columns(bucket, func.sum(amount).label("amount"))
        .group_by(bucket)
        .order_by(bucket)
    )


def _select_category_translations(
        category_ids: list[int],
        locale: str,
):
    """
    Retrieve category translations required by serializers.
    """
    from app.models.category import CategoryTranslation

    return (
        select(
            Category.id.label("category_id"),
            Category.public_id.label("public_id"),
            CategoryTranslation.locale,
            CategoryTranslation.name,
        )
        .join(
            CategoryTranslation,
            CategoryTranslation.category_id == Category.id,
        )
        .where(
            Category.id.in_(category_ids),
            CategoryTranslation.locale.in_(lookup_locales(locale)),
        )
    )


def _select_group_translations(
        category_group_ids: list[int],
        locale: str,
):
    """
    Retrieve category-group translations required by serializers.
    """
    from app.models.category import CategoryGroupTranslation

    return (
        select(
            CategoryGroup.id.label("group_id"),
            CategoryGroup.public_id.label("public_id"),
            CategoryGroupTranslation.locale,
            CategoryGroupTranslation.name,
        )
        .join(
            CategoryGroupTranslation,
            CategoryGroupTranslation.group_id == CategoryGroup.id,
        )
        .where(
            CategoryGroup.id.in_(category_group_ids),
            CategoryGroupTranslation.locale.in_(lookup_locales(locale)),
        )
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
