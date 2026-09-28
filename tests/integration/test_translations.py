"""Every translated endpoint resolves names the same way: requested locale, then en-US."""
from datetime import date
from decimal import Decimal

import pytest

from app.models import TransactionKind
from app.repositories.analytics import get_dashboard_analytics
from app.repositories.category import get_category_groups, get_group_categories
from app.repositories.transaction import create_transaction
from app.schemas.transaction import TransactionEntryWrite
from tests.factories import make_account, make_category, make_user

BILINGUAL = {"en-US": "Food", "fr-FR": "Alimentation"}


@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def category(db):
    return make_category(db, names=BILINGUAL)


def _group_names(db, user, locale) -> list[str]:
    return [group["name"] for group in get_category_groups(db, user.id, locale)["system"]["expense"]]


@pytest.mark.parametrize(
    ("locale", "expected"),
    [("fr-FR", "Alimentation group"), ("en-US", "Food group"), ("de-DE", "Food group")],
)
def test_category_groups(db, user, category, locale, expected):
    assert expected in _group_names(db, user, locale)


def test_untranslated_category_group_is_hidden(db, user):
    make_category(db, names={"fr-FR": "Seulement en français"})

    assert "Seulement en français group" not in _group_names(db, user, "de-DE")


def test_group_categories_fall_back_to_en_us(db, user, category):
    [item] = get_group_categories(db, user.id, category.group.public_id, "de-DE")

    assert item["name"] == "Food"


def test_dashboard_falls_back_to_en_us(db, user, category):
    account = make_account(db, user)
    create_transaction(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("10"), currency="EUR", label="Lunch",
        booked_on=date(2026, 1, 5), account_public_id=account.public_id, category_public_id=category.public_id,
    )], "de-DE")

    [item] = get_dashboard_analytics(db, user.id, "de-DE", date(2026, 1, 1), date(2026, 1, 31)).expenses.items

    assert item.category_group.name == "Food group"
