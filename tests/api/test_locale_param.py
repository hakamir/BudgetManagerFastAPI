import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user, get_db
from app.main import app


def _locale_parameters() -> list[tuple[str, dict]]:
    return [
        (f"{method.upper()} {path}", parameter)
        for path, operations in app.openapi()["paths"].items()
        for method, operation in operations.items()
        for parameter in operation.get("parameters", [])
        if parameter["name"] == "locale"
    ]


def test_every_localized_endpoint_requires_the_locale():
    parameters = _locale_parameters()

    assert len(parameters) >= 16
    for operation, parameter in parameters:
        assert parameter["in"] == "query", operation
        assert parameter["required"] is True, operation
        assert parameter["schema"]["maxLength"] == 10, operation


@pytest.fixture
def client():
    # Validation happens before the endpoint runs: neither a database nor a user is needed.
    app.dependency_overrides[get_db] = lambda: None
    app.dependency_overrides[get_current_user] = lambda: None
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.mark.parametrize("query", ["", "?locale=x", "?locale=much-too-long-tag"])
def test_missing_or_invalid_locale_is_rejected(client, query):
    response = client.get(f"/api/category-groups{query}")

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["query", "locale"]
