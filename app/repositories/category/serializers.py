from app.domain.i18n import pick_translation
from app.models import Category, CategoryGroup


def serialize_category(category: Category, locale: str):
    """
    Shared with the transaction repository, hence public. None only when the
    category has neither the requested locale nor the fallback one.
    """
    translation = pick_translation(category.translations, locale)

    if translation is None:
        return None

    return {
        "public_id": category.public_id,
        "name": translation.name,
        "icon": category.icon,
    }


def _serialize_group(group: CategoryGroup, locale: str, with_categories: bool = False):
    translation = pick_translation(group.translations, locale)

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