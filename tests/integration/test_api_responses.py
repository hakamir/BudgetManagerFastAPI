"""
Shape of the JSON responses, through the real routers.

Phase 4 of the refactoring moves repositories from dicts to Pydantic models:
these tests pin what the frontend receives so that move stays invisible.
"""
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.models import TransactionKind
from app.repositories.transaction import create_transaction
from app.schemas.icon import IconOut
from app.schemas.transaction import TransactionEntryWrite
from tests.factories import make_account, make_category, make_user

LOCALE = {"locale": "en-US"}
ICON_KEYS = {"id", "name", "src"}


@pytest.fixture
def user(db):
    return make_user(db)


@pytest.fixture
def client(db, user):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_accounts(client, db, user):
    make_account(db, user, label="Checking", initial_balance=Decimal("100"))

    [account] = client.get("/api/accounts").json()

    assert account.keys() == {"public_id", "label", "currency", "initial_balance", "balance", "created_at"}
    assert (account["label"], account["currency"], Decimal(account["balance"])) == ("Checking", "EUR", Decimal("100"))


def test_create_account(client):
    response = client.post("/api/accounts", json={"label": "Savings", "currency": "eur", "initial_balance": "12.50"})

    assert response.status_code == 201
    assert response.json().keys() == {"public_id", "label", "currency", "initial_balance", "balance", "created_at"}
    assert (response.json()["currency"], Decimal(response.json()["balance"])) == ("EUR", Decimal("12.5"))


def test_category_groups(client, db):
    make_category(db, names={"en-US": "Food"})
    body = client.get("/api/category-groups", params=LOCALE).json()

    assert body.keys() == {"locale", "system", "user"}
    assert body["system"].keys() == body["user"].keys() == {"expense", "income"}
    group = next(g for g in body["system"]["expense"] if g["name"] == "Food group")
    assert group.keys() == {"public_id", "name", "icon"}


def test_category_tree(client, db):
    make_category(db, names={"en-US": "Food"})
    body = client.get("/api/category-groups/tree", params=LOCALE).json()

    group = next(g for g in body["system"]["expense"] if g["name"] == "Food group")
    assert group.keys() == {"public_id", "name", "icon", "categories"}
    assert [category["name"] for category in group["categories"]] == ["Food"]
    assert group["categories"][0].keys() == {"public_id", "name", "icon"}


def test_group_categories(client, db):
    category = make_category(db, names={"en-US": "Food"})

    [item] = client.get(f"/api/category-groups/{category.group.public_id}/categories", params=LOCALE).json()

    assert item == {"public_id": str(category.public_id), "name": "Food", "icon": None}


def test_transaction(client, db, user):
    account, category = make_account(db, user), make_category(db, names={"en-US": "Food"})
    [created] = create_transaction(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("42"), currency="EUR", label="Lunch", booked_on=date(2026, 1, 5),
        account_public_id=account.public_id, category_public_id=category.public_id,
    )], "en-US")

    body = client.get(f"/api/transactions/{created.public_id}", params=LOCALE).json()

    assert body.keys() == {
        "public_id", "kind", "amount", "currency", "label", "description", "booked_on", "category", "account",
        "counterparty_account", "recurring_transaction", "created_at", "updated_at",
    }
    assert body["account"] == {"public_id": str(account.public_id), "label": "Checking", "currency": "EUR"}
    assert body["category"] == {"public_id": str(category.public_id), "name": "Food", "icon": None}
    assert body["counterparty_account"] is None


def test_domain_errors_reach_the_client(client, db):
    response = client.get(f"/api/category-groups/{make_category(db, owner=make_user(db)).group.public_id}/categories",
                          params=LOCALE)

    assert (response.status_code, response.json()) == (404, {"detail": "Category group not found"})


def test_icon_keys_are_stable():
    """IconOut is embedded in categories and groups; its keys are part of the contract."""
    assert set(IconOut.model_fields) == ICON_KEYS


def test_transaction_list_and_search(client, db, user):
    account, category = make_account(db, user), make_category(db, names={"en-US": "Food"})
    create_transaction(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("42"), currency="EUR", label="Lunch", booked_on=date(2026, 1, 5),
        account_public_id=account.public_id, category_public_id=category.public_id,
    )], "en-US")

    listing = client.get("/api/transactions", params=LOCALE).json()
    assert listing.keys() == {"locale", "total", "limit", "offset", "items"}
    assert (listing["total"], [item["label"] for item in listing["items"]]) == (1, ["Lunch"])

    search = client.get("/api/transactions/search", params={**LOCALE, "q": "lunch"}).json()
    assert search.keys() == {"locale", "query", "total", "limit", "offset", "items"}
    assert search["items"][0]["matched_fields"] == ["label"]

    empty = client.get("/api/transactions/search", params={**LOCALE, "q": " , "}).json()
    assert (empty["total"], empty["items"]) == (0, [])
