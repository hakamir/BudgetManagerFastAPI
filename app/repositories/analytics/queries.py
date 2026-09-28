from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Date, and_, case, cast, distinct, func, select, or_, Numeric, true
from sqlalchemy.orm import aliased

from app.models import (
    Account,
    AccountHolder,
    Category,
    CategoryGroup,
    Posting,
    Transaction,
)
from app.models.category import CategoryType
from app.models.transaction import TransactionKind
from app.schemas.analytics import AnalyticsGranularity, AnalyticsSeriesPoint


def _bucket_column(granularity: AnalyticsGranularity):
    """
    Build the SQL expression used to group transactions into time buckets.

    The enum is controlled by the application, so only known PostgreSQL
    date_trunc values can reach this expression.
    """
    return cast(func.date_trunc(granularity.value, Transaction.booked_on), Date).label("bucket")


def _display_amount_column():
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


def _category_transaction_access_expression(user_id: int):
    """
    Restrict analytics to transactions involving an account held by the user.

    A category posting does not carry an account_id because Posting enforces
    account/category XOR. The account leg therefore has to be resolved through
    another posting belonging to the same transaction.
    """
    account_posting = aliased(Posting, name="access_account_posting")

    return (
        select(account_posting.id)
        .join(Account, Account.id == account_posting.account_id)
        .join(AccountHolder, AccountHolder.account_id == Account.id)
        .where(
            account_posting.transaction_id == Transaction.id,
            AccountHolder.user_id == user_id,
        )
        .exists()
    )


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
            _account_filter_expression(account_id),
            _category_transaction_access_expression(user_id),
            _category_group_ownership_expression(user_id),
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


def _category_group_ownership_expression(user_id: int):
    """Restrict to system groups or groups owned by the user."""
    return or_(
        CategoryGroup.source == "system",
        CategoryGroup.owner_id == user_id,
    )


def _account_filter_expression(account_id: int | None):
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


def category_group_breakdown_query(
        user_id: int,
        booked_from: date,
        booked_to: date,
        category_type: CategoryType,
        account_id: int | None,
):
    """Aggregate a period by category group. Used by the dashboard. """
    amount = _display_amount_column()

    return (
        _analytics_base(
            user_id=user_id,
            booked_from=booked_from,
            booked_to=booked_to,
            category_type=category_type,
            account_id=account_id,
        )
        .add_columns(
            CategoryGroup.id.label("group_id"),
            CategoryGroup.public_id.label("group_public_id"),
            func.sum(amount).label("total"),
            func.count(distinct(Posting.transaction_id)).label("transaction_count"),
        )
        .group_by(CategoryGroup.id, CategoryGroup.public_id)
        .order_by(func.sum(amount).desc())
    )


def category_total_query(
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
    amount = _display_amount_column()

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


def _fill_series_gaps(
        rows,
        start: date,
        end: date,
        granularity: AnalyticsGranularity,
) -> list[AnalyticsSeriesPoint]:
    """Complete buckets without transaction with a zero amount."""
    amounts_by_bucket = {row.bucket: row.amount or Decimal("0") for row in rows}

    buckets: list[date] = []
    current = start
    if granularity == AnalyticsGranularity.YEAR:
        current = current.replace(month=1, day=1)
        while current <= end:
            buckets.append(current)
            current = date(current.year + 1, 1, 1)
    elif granularity == AnalyticsGranularity.MONTH:
        current = current.replace(day=1)
        while current <= end:
            buckets.append(current)
            year = current.year + (current.month // 12)
            month = current.month % 12 + 1
            current = date(year, month, 1)
    else:  # DAY / WEEK
        step = timedelta(days=1 if granularity == AnalyticsGranularity.DAY else 7)
        while current <= end:
            buckets.append(current)
            current += step

    return [
        AnalyticsSeriesPoint(date=bucket, amount=amounts_by_bucket.get(bucket, Decimal("0")))
        for bucket in buckets
    ]


def category_breakdown_query(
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
    amount = _display_amount_column()

    columns = [
        Category.id.label("category_id"),
        Category.public_id.label("category_public_id"),
        func.sum(amount).label("amount"),
        func.count(distinct(Posting.transaction_id)).label("transaction_count"),
    ]
    group_by = [Category.id, Category.public_id]

    if granularity is not None:
        bucket = _bucket_column(granularity)
        columns.append(bucket)
        group_by.append(bucket)

    query = (
        _analytics_base(user_id, booked_from, booked_to, category_group_id=category_group_id)
        .add_columns(*columns)
        .group_by(*group_by)
        .order_by(*group_by)
    )

    return query


def dashboard_totals_query(
        user_id: int,
        previous_start: date,
        current_end: date,
        current_start: date,
        account_id: int,
):
    """Une requête unique : totaux/comptes courant+précédent pour income et expense."""
    amount = _display_amount_column()
    is_current = Transaction.booked_on >= current_start

    return (
        select(
            CategoryGroup.type.label("category_type"),
            func.coalesce(
                func.sum(case((is_current, amount), else_=0)), 0
            ).label("current_total"),
            func.coalesce(
                func.sum(case((~is_current, amount), else_=0)), 0
            ).label("previous_total"),
            func.count(
                distinct(case((is_current, Posting.transaction_id), else_=None))
            ).label("current_count"),
        )
        .select_from(Posting)
        .join(Transaction, Transaction.id == Posting.transaction_id)
        .join(Category, Category.id == Posting.category_id)
        .join(CategoryGroup, CategoryGroup.id == Category.group_id)
        .where(
            Posting.category_id.is_not(None),
            Transaction.booked_on >= previous_start,
            Transaction.booked_on <= current_end,
            _category_transaction_access_expression(user_id),
            _category_group_ownership_expression(user_id),
            _account_filter_expression(account_id),
            or_(
                and_(CategoryGroup.type == CategoryType.EXPENSE, Transaction.kind == TransactionKind.EXPENSE),
                and_(CategoryGroup.type == CategoryType.INCOME, Transaction.kind == TransactionKind.INCOME),
            ),
        )
        .group_by(CategoryGroup.type)
    )


def category_group_transaction_values_query(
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
    amount = _display_amount_column()

    return (
        _analytics_base(user_id, booked_from, booked_to, category_group_id=category_group_id)
        .add_columns(
            Posting.transaction_id.label("transaction_id"),
            func.sum(amount).label("amount"),
        )
        .group_by(Posting.transaction_id)
    )


def category_group_period_stats_query(
        user_id: int,
        booked_from: date,
        booked_to: date,
        category_group_id: int,
):
    """
    Calculate period-level statistics for a category group.

    The median is calculated by PostgreSQL using percentile_cont.
    """
    transaction_values = category_group_transaction_values_query(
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


def category_group_series_query(
        user_id: int,
        booked_from: date,
        booked_to: date,
        granularity: AnalyticsGranularity,
        category_group_id: int,
):
    """
    Return a time series for one category group.
    """
    bucket = _bucket_column(granularity)
    amount = _display_amount_column()

    return (
        _analytics_base(user_id, booked_from, booked_to, category_group_id=category_group_id)
        .add_columns(bucket, func.sum(amount).label("amount"))
        .group_by(bucket)
        .order_by(bucket)
    )


def category_group_by_public_id_query(
        user_id: int,
        category_group_public_id: UUID,
):
    """
    Resolve an accessible category group from its public UUID.

    System groups are accessible to every user; user-owned groups are
    accessible only to their owners.
    """
    return (
        select(CategoryGroup)
        .where(
            CategoryGroup.public_id == category_group_public_id,
            or_(
                CategoryGroup.source == "system",
                CategoryGroup.owner_id == user_id,
            ),
        )
    )


def category_by_public_ids_query(
        user_id: int,
        category_public_ids: list[UUID],
):
    """
    Resolve explicitly requested categories.

    System categories and categories owned by the current user are accepted.
    """
    return (
        select(Category)
        .where(
            Category.public_id.in_(category_public_ids),
            or_(
                Category.source == "system",
                Category.owner_id == user_id,
            ),
        )
    )


def category_display_query(
        category_ids: list[int],
        locale: str,
        fallback_locale: str,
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
            CategoryTranslation.locale.in_(
                [locale, fallback_locale]
            ),
        )
    )


def category_group_display_query(
        category_group_ids: list[int],
        locale: str,
        fallback_locale: str,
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
            CategoryGroupTranslation.locale.in_(
                [locale, fallback_locale]
            ),
        )
    )
