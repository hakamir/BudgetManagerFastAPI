import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.errors import register_exception_handlers
from app.domain.errors import ConflictError, DomainError, InvalidInputError, NotFoundError


class _SpecificNotFound(NotFoundError):
    pass


@pytest.fixture
def client() -> TestClient:
    """A bare app: the handlers are tested in isolation from routers, database and auth."""
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/raise/{name}")
    def raise_error(name: str):
        errors: dict[str, DomainError] = {
            "not-found": NotFoundError("Account not found"),
            "conflict": ConflictError("Archived account cannot be deleted"),
            "invalid": InvalidInputError("Kind does not match"),
            "subclass": _SpecificNotFound("Revision not found"),
        }
        raise errors[name]

    return TestClient(app)


@pytest.mark.parametrize(
    ("name", "status_code", "detail"),
    [
        ("not-found", 404, "Account not found"),
        ("conflict", 409, "Archived account cannot be deleted"),
        ("invalid", 422, "Kind does not match"),
        ("subclass", 404, "Revision not found"),
    ],
)
def test_domain_errors_are_translated_to_http(client, name, status_code, detail):
    response = client.get(f"/raise/{name}")

    assert response.status_code == status_code
    assert response.json() == {"detail": detail}
