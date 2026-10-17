from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.errors import register_exception_handlers
from app.domain.errors import ConflictError, InvalidInputError, LeaveBlockedError


def _get_boom(error: Exception):
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    def boom():
        raise error

    return TestClient(app).get("/boom")


def test_a_blocked_leave_lists_the_transactions_to_unlink():
    expense, income = uuid4(), uuid4()

    response = _get_boom(LeaveBlockedError("Blocked", expense_public_ids=[expense], income_public_ids=[income]))

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Blocked", "expense_public_ids": [str(expense)], "income_public_ids": [str(income)],
    }


def test_the_other_conflicts_keep_their_plain_body():
    response = _get_boom(ConflictError("Nope"))

    assert (response.status_code, response.json()) == (409, {"detail": "Nope"})


def test_the_other_domain_errors_are_not_affected():
    response = _get_boom(InvalidInputError("Bad"))

    assert (response.status_code, response.json()) == (422, {"detail": "Bad"})
