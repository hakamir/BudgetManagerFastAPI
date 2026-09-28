"""
Translation lookup, the same everywhere: the requested locale, then FALLBACK_LOCALE.

The request always states its locale; the fallback only covers content not yet
translated into it, so an entity is never hidden for lack of a translation.
"""
from collections.abc import Iterable, Mapping
from operator import attrgetter

FALLBACK_LOCALE = "en-US"

_locale = attrgetter("locale")


def localized[V](values_by_locale: Mapping[str, V], locale: str) -> V | None:
    """Value for `locale`, else for FALLBACK_LOCALE, else None."""
    if locale in values_by_locale:
        return values_by_locale[locale]

    return values_by_locale.get(FALLBACK_LOCALE)


def pick_translation[T](translations: Iterable[T], locale: str) -> T | None:
    """Translation for `locale`, else for FALLBACK_LOCALE, else None. Items expose a `locale` attribute."""
    return localized({_locale(translation): translation for translation in translations}, locale)


def lookup_locales(locale: str) -> list[str]:
    """Locales to load from the database to resolve `locale` with its fallback."""
    return list(dict.fromkeys([locale, FALLBACK_LOCALE]))
