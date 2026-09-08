from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import cast, func, Date, case, select
from sqlalchemy.orm import Session

from app.models import Transaction, CategoryGroup, Posting, CategoryTranslation
from app.models.category import CategoryType, Category, CategoryGroupTranslation
from app.repositories.analytics.resolvers import _resolve_account_filter, _resolve_requested_categories
from app.repositories.transaction.serializers import FALLBACK_LOCALE
from app.schemas.analytics import AnalyticsGranularity, CategoryRef, AnalyticsSeriesPoint, CategoryAnalytics, \
    CategoryGroupAnalytics


@dataclass(frozen=True)
class CategoryGroupInfo:
    id: int
    public_id: UUID
    name: str


def _bucket_column(granularity: AnalyticsGranularity):
    """
    granularity.value comes from a Pydantic enum, never raw user input --
    safe to pass straight to date_trunc without a whitelist check.
    """
    return cast(func.date_trunc(granularity.value, Transaction.booked_on), Date).label("bucket")


def _display_amount_column():
    """
    A category posting on an income group carries a negative amount (the
    contrepartie of a positive account posting -- see Posting's sign
    convention). Flipped here so totals read naturally regardless of kind.
    """
    return case(
        (CategoryGroup.type == CategoryType.INCOME, -Posting.amount),
        else_=Posting.amount,
    ).label("amount")


def _aggregate_query(
        user_id: int,
        booked_from: date | None,
        booked_to: date | None,
        granularity: AnalyticsGranularity,
        account_id: int | None,
        category_group_public_ids: list[UUID] | None,
        category_public_ids: list[UUID] | None,
):
    bucket = _bucket_column(granularity)
    amount = _display_amount_column()

    query = (
        select(Category.id.label("category_id"), bucket, func.sum(amount).label("amount"))
        .select_from(Posting)
        .join(Transaction, Transaction.id == Posting.transaction_id)
        .join(Category, Category.id == Posting.category_id)
        .join(CategoryGroup, CategoryGroup.id == Category.group_id)
        .where(
            Posting.category_id.is_not(None),
            Transaction.created_by_id == user_id,
        )
        .group_by(Category.id, bucket)
    )

    if booked_from is not None:
        query = query.where(Transaction.booked_on >= booked_from)

    if booked_to is not None:
        query = query.where(Transaction.booked_on <= booked_to)

    if account_id is not None:
        # ck_posting_account_xor_category: the category posting never carries
        # account_id itself, so the account leg is the transaction's other row.
        query = query.where(
            select(Posting.id)
            .where(Posting.transaction_id == Transaction.id, Posting.account_id == account_id)
            .exists()
        )

    if category_group_public_ids:
        query = query.where(CategoryGroup.public_id.in_(category_group_public_ids))

    if category_public_ids:
        query = query.where(Category.public_id.in_(category_public_ids))

    return query


def _category_display_info(db: Session, category_ids: list[int], locale: str) -> dict[int, CategoryRef]:
    """
    Translation fallback mirrors search: requested locale first, then
    FALLBACK_LOCALE.
    """
    if not category_ids:
        return {}

    rows = db.execute(
        select(Category.id, Category.public_id, CategoryTranslation.locale, CategoryTranslation.name)
        .join(CategoryTranslation, CategoryTranslation.category_id == Category.id)
        .where(Category.id.in_(category_ids), CategoryTranslation.locale.in_([locale, FALLBACK_LOCALE]))
    ).all()

    by_category: dict[int, dict] = {}

    for category_id, public_id, row_locale, name in rows:
        by_category.setdefault(category_id, {})[row_locale] = (public_id, name)

    return {
        category_id: CategoryRef(
            public_id=(by_locale.get(locale) or by_locale.get(FALLBACK_LOCALE))[0],
            name=(by_locale.get(locale) or by_locale.get(FALLBACK_LOCALE))[1],
        ) for category_id, by_locale in by_category.items()
    }


def _category_group_display_info(
    db: Session,
    category_ids: list[int],
    locale: str,
) -> tuple[
    dict[int, int],
    dict[int, CategoryGroupInfo],
]:
    if not category_ids:
        return {}, {}

    rows = db.execute(
        select(
            Category.id,
            CategoryGroup.id,
            CategoryGroup.public_id,
            CategoryGroupTranslation.locale,
            CategoryGroupTranslation.name,
        )
        .join(CategoryGroup, CategoryGroup.id == Category.group_id)
        .join(
            CategoryGroupTranslation,
            CategoryGroupTranslation.group_id == CategoryGroup.id,
        )
        .where(
            Category.id.in_(category_ids),
            CategoryGroupTranslation.locale.in_(
                [locale, FALLBACK_LOCALE]
            )
        )
    ).all()

    category_to_group: dict[int, int] = {}

    groups: dict[int, dict] = {}

    for (
        category_id,
        group_id,
        group_public_id,
        row_locale,
        name,
    ) in rows:

        category_to_group[category_id] = group_id

        group = groups.setdefault(
            group_id,
            {
                "public_id": group_public_id,
                "translations": {}
            }
        )

        group["translations"][row_locale] = name

    group_infos = {
        group_id: CategoryGroupInfo(
            id=group_id,
            public_id=data["public_id"],
            name=(
                data["translations"].get(locale)
                or data["translations"].get(FALLBACK_LOCALE)
            )
        )
        for group_id, data in groups.items()
    }

    return category_to_group, group_infos


def get_category_analytics(
        db: Session,
        user_id: int,
        locale: str,
        booked_from: date | None,
        booked_to: date | None,
        granularity: AnalyticsGranularity,
        account_public_id: UUID | None,
        category_group_public_ids: list[UUID] | None,
        category_public_ids: list[UUID] | None,
) -> list[CategoryGroupAnalytics]:
    account_id = _resolve_account_filter(db, user_id, account_public_id)
    requested_categories = _resolve_requested_categories(db, user_id, category_public_ids)

    rows = db.execute(
        _aggregate_query(
            user_id, booked_from, booked_to, granularity, account_id, category_group_public_ids, category_public_ids
        )
    ).all()

    series_by_category: dict[int, list[AnalyticsSeriesPoint]] = {}

    for category_id, bucket, amount in rows:
        series_by_category.setdefault(category_id, []).append(
            AnalyticsSeriesPoint(date=bucket, amount=amount)
        )

    for category in requested_categories:
        series_by_category.setdefault(category.id, [])

    category_ids = list(series_by_category.keys())
    category_display_info = _category_display_info(db, category_ids, locale)

    category_to_group, group_infos = _category_group_display_info(db, category_ids, locale)

    categories_by_group: dict[int, list[CategoryAnalytics]] = {}

    for category_id, series in series_by_category.items():
        if category_id not in category_display_info:
            continue

        group_id = category_to_group[category_id]

        category_analytics = CategoryAnalytics(
            category=category_display_info[category_id],
            total=sum((p.amount for p in series), start=Decimal("0")),
            series=sorted(series, key=lambda p: p.date)
        )

        categories_by_group.setdefault(group_id, []).append(category_analytics)

    groups = [
        CategoryGroupAnalytics(
            public_id=group_info.public_id,
            name=group_info.name,
            categories=sorted(
                categories,
                key=lambda category: category.total,
                reverse=True,
            ),
        )
        for group_id, categories in categories_by_group.items()
        if (group_info := group_infos[group_id])
    ]
    groups.sort(key=lambda group: sum((c.total for c in group.categories), start=Decimal("0")), reverse=True)

    return groups
