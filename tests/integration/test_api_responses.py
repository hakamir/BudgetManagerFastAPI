"""
Shape of the JSON responses, through the real routers.

Phase 4 of the refactoring moves repositories from dicts to Pydantic models:
these tests pin what the frontend receives so that move stays invisible.
"""
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app
from app.models import TransactionKind
from app.services.transactions import create_transactions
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
    [created] = create_transactions(db, user.id, [TransactionEntryWrite(
        kind=TransactionKind.EXPENSE, amount=Decimal("42"), currency="EUR", label="Lunch", booked_on=date(2026, 1, 5),
        account_public_id=account.public_id, category_public_id=category.public_id,
    )], "en-US")

    body = client.get(f"/api/transactions/{created.public_id}", params=LOCALE).json()

    assert body.keys() == {
        "public_id", "kind", "amount", "currency", "label", "description", "booked_on", "category", "account",
        "counterparty_account", "recurring_transaction", "sharing_group_public_id", "sharing_settlement_public_id",
        "paid_by_user_public_id", "sharing_income_allocations", "created_at", "updated_at",
    }
    assert body["sharing_group_public_id"] is None
    assert body["paid_by_user_public_id"] is None
    assert body["sharing_income_allocations"] == []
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
    create_transactions(db, user.id, [TransactionEntryWrite(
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


def test_current_user(client, user):
    body = client.get("/api/users/me").json()

    assert body.keys() == {"public_id", "email", "role", "profile"}
    assert body["profile"].keys() == {"firstname", "lastname", "currency", "locale", "timezone", "is_completed"}
    assert (body["email"], body["profile"]["is_completed"]) == (user.email, False)


def test_update_current_user(client):
    response = client.put("/api/users/me", json={
        "firstname": "Ada", "lastname": "Lovelace", "currency": "EUR", "locale": "en-US", "timezone": "Europe/London",
    })

    assert response.status_code == 200
    assert (response.json()["profile"]["firstname"], response.json()["profile"]["is_completed"]) == ("Ada", True)


def test_onboarding(client, db, user):
    assert client.get("/api/users/me/onboarding").json() == {
        "completed_steps": [], "next_step": "profile", "is_complete": False,
    }

    make_account(db, user)
    assert client.get("/api/users/me/onboarding").json()["completed_steps"] == ["account"]


RECURRING_KEYS = {
    "public_id", "kind", "currency", "label", "description", "interval_unit", "interval_count", "anchor_to_month_end",
    "start_date", "end_date", "max_occurrences", "occurrences_generated", "next_run_on", "last_generated_on",
    "is_active", "postings",
}


def test_recurring(client, db, user):
    account, category = make_account(db, user), make_category(db, names={"en-US": "Rent"})
    created = client.post("/api/recurring", params=LOCALE, json={
        "kind": "expense", "amount": "800", "currency": "EUR", "label": "Rent", "interval_unit": "month",
        "start_date": "2099-01-01", "account_public_id": str(account.public_id),
        "category_public_id": str(category.public_id),
    })

    assert created.status_code == 201
    body = created.json()
    assert body.keys() == RECURRING_KEYS
    assert body["start_date"] == "2099-01-01"
    by_leg = {("category" if p["category_public_id"] else "account"): p for p in body["postings"]}
    assert by_leg["category"] == {
        "account_public_id": None, "category_public_id": str(category.public_id), "category_name": "Rent",
        "attributed_to_public_id": None, "amount": "800.0000", "icon": None,
    }
    assert Decimal(by_leg["account"]["amount"]) == Decimal("-800")

    listing = client.get("/api/recurring", params=LOCALE).json()
    assert listing.keys() == {"items", "total", "limit", "offset"}
    assert [item["public_id"] for item in listing["items"]] == [body["public_id"]]

    [revision] = client.get(f"/api/recurring/{body['public_id']}/revisions").json()
    assert revision.keys() == {"public_id", "effective_from", "amount"}


def test_sharing_group_filter_of_an_unknown_group_is_a_404(client):
    response = client.get("/api/transactions", params={**LOCALE, "sharing_group": str(uuid4())})

    assert (response.status_code, response.json()) == (404, {"detail": "Sharing group not found"})