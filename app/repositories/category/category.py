from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.models import Category
from app.models.category import CategoryGroup
from app.repositories.filters import accessible_category_group
from app.repositories.category.serializers import _serialize_group, serialize_category
from app.schemas.responses.category_groups import CategoryGroupsWithCategoriesResponse


def get_category_groups(
        db: Session,
        user_id: int,
        locale: str,
) -> dict:
    groups = db.scalars(
        select(CategoryGroup)
        .where(accessible_category_group(user_id))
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
        .where(accessible_category_group(user_id))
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
    group = db.scalar(
        select(CategoryGroup)
        .where(CategoryGroup.public_id == group_public_id)
        .where(accessible_category_group(user_id))
        .options(
            selectinload(CategoryGroup.categories)
            .selectinload(Category.translations),

            selectinload(CategoryGroup.categories)
            .selectinload(Category.icon),
        )
    )

    if group is None:
        raise HTTPException(status_code=404, detail="Group not found")

    categories = []

    for category in group.categories:
        data = serialize_category(category, locale)
        if data:
            categories.append(data)

    return categories
