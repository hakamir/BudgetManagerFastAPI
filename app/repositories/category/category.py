from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from app.domain.errors import NotFoundError
from app.models import Category
from app.models.category import CategoryGroup
from app.repositories.access import can_access_category, can_access_category_group
from app.repositories.category.serializers import _serialize_group, serialize_category
from app.schemas.responses.category_groups import CategoryGroupsWithCategoriesResponse


def get_accessible_category(db: Session, user_id: int, public_id: UUID) -> Category:
    """A category the user may book against -- system, or one of their own. Its group is loaded."""
    category = db.scalar(
        select(Category)
        .options(joinedload(Category.group))
        .where(Category.public_id == public_id, can_access_category(user_id))
    )

    if category is None:
        raise NotFoundError("Category not found")

    return category


def get_accessible_category_group(db: Session, user_id: int, public_id: UUID, *options: ORMOption) -> CategoryGroup:
    group = db.scalar(
        select(CategoryGroup)
        .where(CategoryGroup.public_id == public_id, can_access_category_group(user_id))
        .options(*options)
    )

    if group is None:
        raise NotFoundError("Category group not found")

    return group


def get_category_groups(
        db: Session,
        user_id: int,
        locale: str,
) -> dict:
    groups = db.scalars(
        select(CategoryGroup)
        .where(can_access_category_group(user_id))
        .options(
            selectinload(CategoryGroup.translations),
            selectinload(CategoryGroup.icon),
        )
        .order_by(CategoryGroup.type, CategoryGroup.id)
    ).all()

    response = {
        "locale": locale,
        "system": {
            "expense": [],
            "income": [],
        },
        "user": {
            "expense": [],
            "income": [],
        },
    }

    for group in groups:
        group_data = _serialize_group(group, locale)

        if group_data is None:
            continue

        response[group.source.value][group.type.value].append(group_data)
    return response


def get_category_groups_with_categories(
        db: Session,
        user_id: int,
        locale: str,
) -> CategoryGroupsWithCategoriesResponse:
    groups = db.scalars(
        select(CategoryGroup)
        .where(can_access_category_group(user_id))
        .options(
            selectinload(CategoryGroup.icon),
            selectinload(CategoryGroup.translations),
            selectinload(CategoryGroup.categories)
            .selectinload(Category.translations),

            selectinload(CategoryGroup.categories)
            .selectinload(Category.icon),
        )
        .order_by(CategoryGroup.type, CategoryGroup.id)
    ).all()

    response = {
        "locale": locale,
        "system": {
            "expense": [],
            "income": [],
        },
        "user": {
            "expense": [],
            "income": [],
        },
    }

    for group in groups:
        group_data = _serialize_group(group, locale, with_categories=True)

        if group_data is None:
            continue

        response[group.source.value][group.type.value].append(group_data)
    return response


def get_group_categories(
        db: Session,
        user_id: int,
        group_public_id: UUID,
        locale: str
) -> list[dict]:
    group = get_accessible_category_group(
        db, user_id, group_public_id,
        selectinload(CategoryGroup.categories).selectinload(Category.translations),
        selectinload(CategoryGroup.categories).selectinload(Category.icon),
    )

    categories = []

    for category in group.categories:
        data = serialize_category(category, locale)
        if data:
            categories.append(data)

    return categories
