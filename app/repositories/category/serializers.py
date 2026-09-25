from app.models import Category, CategoryGroup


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