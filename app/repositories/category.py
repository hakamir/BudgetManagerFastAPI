from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.models import Category
from app.models.category import CategoryGroup
from app.repositories.filters import accessible_category_group


def _translation(translations, locale: str):
    return next((t for t in translations if t.locale == locale), None)


def serialize_category(category: Category, locale: str, fallback_locale: str | None = None):
    """
    Shared with the transaction repository, hence public.

    `fallback_locale` is opt-in: the category endpoints drop an untranslated
    category from the listing, but a transaction cannot be dropped just because
    its category lacks a translation.
    """
    translation = _translation(category.translations, locale)

    if translation is None and fallback_locale:
        translation = _translation(category.translations, fallback_locale)

    if translation is None:
        return None

    return {
        "public_id": category.public_id,
        "name": translation.name,
        "icon": category.icon,
    }


def _serialize_group(group: CategoryGroup, locale: str, with_categories: bool = False):
    translation = _translation(group.translations, locale)

    if translation is None:
        return None

    if not with_categories:
        return {
            "public_id": group.public_id,
            "name": translation.name,
            "icon": group.icon,
        }

    categories = []

    for category in group.categories:
        data = serialize_category(category, locale)
        if data:
            categories.append(data)

    return {
        "public_id": group.public_id,
        "name": translation.name,
        "icon": group.icon,
        "categories": categories,
    }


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
) -> dict:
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
