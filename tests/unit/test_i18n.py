from dataclasses import dataclass

import pytest

from app.domain.i18n import FALLBACK_LOCALE, localized, lookup_locales, pick_translation


@dataclass
class Tr:
    locale: str
    name: str


FR = Tr("fr-FR", "Alimentation")
EN = Tr("en-US", "Food")


@pytest.mark.parametrize(
    ("translations", "locale", "expected"),
    [
        ([FR, EN], "fr-FR", FR),  # requested locale first
        ([FR, EN], "en-US", EN),
        ([FR, EN], "de-DE", EN),  # fallback
        ([FR], "de-DE", None),  # neither the requested locale nor the fallback
        ([FR], "fr-CA", None),  # no language-prefix matching
        ([], "fr-FR", None),
    ],
)
def test_pick_translation(translations, locale, expected):
    assert pick_translation(translations, locale) is expected


def test_localized_keeps_falsy_values_of_the_requested_locale():
    assert localized({"fr-FR": "", FALLBACK_LOCALE: "Food"}, "fr-FR") == ""


@pytest.mark.parametrize(
    ("locale", "expected"),
    [("fr-FR", ["fr-FR", FALLBACK_LOCALE]), (FALLBACK_LOCALE, [FALLBACK_LOCALE])],
)
def test_lookup_locales(locale, expected):
    assert lookup_locales(locale) == expected
