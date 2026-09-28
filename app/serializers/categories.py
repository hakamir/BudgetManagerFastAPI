from collections.abc import Callable, Iterable

from app.domain.i18n import pick_translation
from app.models import Category, CategoryGroup
from app.models.category import CategorySource, CategoryType
from app.schemas.category import CategoryItemOut
from app.schemas.category_group import CategoryGroupItemOut, CategoryGroupWithCategoriesOut
from app.schemas.responses.category_groups import CategoryGroupsResponse, CategoryGroupsWithCategoriesResponse

# Serializers return None for an entity translated neither in the requested
# locale nor in the fallback one: listings skip it.


def serialize_category(category: Category, locale: str) -> CategoryItemOut | None:
    translation = pick_translation(category.translations, locale)

    if translation is None:
        return None

    return CategoryItemOut(public_id=category.public_id, name=translation.name, icon=category.icon)


def serialize_categories(categories: Iterable[Category], locale: str) -> list[CategoryItemOut]:
    items: list[CategoryItemOut] = []

    for category in categories:
        item = serialize_category(category, locale)
        if item is not None:
            items.append(item)

    return items


def serialize_category_group(group: CategoryGroup, locale: str) -> CategoryGroupItemOut | None:
    translation = pick_translation(group.translations, locale)

    if translation is None:
        return None

    return CategoryGroupItemOut(public_id=group.public_id, name=translation.name, icon=group.icon)


def serialize_category_group_with_categories(group: CategoryGroup, locale: str) -> CategoryGroupWithCategoriesOut | None:
    item = serialize_category_group(group, locale)

    if item is None:
        return None

    return CategoryGroupWithCategoriesOut(
        **item.model_dump(), categories=serialize_categories(group.categories, locale),
    )


def _by_source_and_type[T](groups: Iterable[CategoryGroup], serialize: Callable[[CategoryGroup], T | None]) -> dict:
    """{source: {type: [items]}}, every source and type present even when empty, in the order of `groups`."""
    buckets: dict[str, dict[str, list[T]]] = {
        source.value: {group_type.value: [] for group_type in CategoryType} for source in CategorySource
    }

    for group in groups:
        item = serialize(group)
        if item is not None:
            buckets[group.source.value][group.type.value].append(item)

    return buckets


def serialize_category_groups(groups: Iterable[CategoryGroup], locale: str) -> CategoryGroupsResponse:
    return CategoryGroupsResponse(
        locale=locale, **_by_source_and_type(groups, lambda group: serialize_category_group(group, locale)),
    )


def serialize_category_tree(groups: Iterable[CategoryGroup], locale: str) -> CategoryGroupsWithCategoriesResponse:
    return CategoryGroupsWithCategoriesResponse(
        locale=locale,
        **_by_source_and_type(groups, lambda group: serialize_category_group_with_categories(group, locale)),
    )
