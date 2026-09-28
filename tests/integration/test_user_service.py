import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_db
from app.domain.errors import ConflictError
from app.domain.onboarding import OnboardingStep
from app.main import app
from app.services import users as user_service
from app.services.onboarding import get_onboarding_status
from tests.factories import make_account

EMAIL, PASSWORD = "ada@example.com", "correct horse battery staple"


def test_registered_user_has_an_empty_profile(db):
    user = user_service.register_user(db, EMAIL, PASSWORD)

    assert user.password_hash != PASSWORD
    assert user.profile is not None and user.profile.is_completed is False


def test_email_cannot_be_registered_twice(db):
    user_service.register_user(db, EMAIL, PASSWORD)

    with pytest.raises(ConflictError):
        user_service.register_user(db, EMAIL, "another password")


@pytest.mark.parametrize(
    ("email", "password", "authenticated"),
    [(EMAIL, PASSWORD, True), (EMAIL, "wrong password", False), ("unknown@example.com", PASSWORD, False)],
)
def test_authenticate(db, email, password, authenticated):
    registered = user_service.register_user(db, EMAIL, PASSWORD)

    assert user_service.authenticate(db, email, password) == (registered if authenticated else None)


def test_onboarding_goes_through_profile_then_account(db):
    user = user_service.register_user(db, EMAIL, PASSWORD)
    assert get_onboarding_status(db, user).next_step == OnboardingStep.PROFILE

    user.profile.firstname, user.profile.lastname = "Ada", "Lovelace"
    assert get_onboarding_status(db, user).next_step == OnboardingStep.ACCOUNT

    make_account(db, user)
    status = get_onboarding_status(db, user)
    assert (status.completed_steps, status.is_complete) == ([OnboardingStep.PROFILE, OnboardingStep.ACCOUNT], True)


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_register_endpoint(client):
    payload = {"email": EMAIL, "password": PASSWORD}

    assert client.post("/api/auth/register", json=payload).status_code == 201
    assert client.post("/api/auth/register", json=payload).json() == {"detail": "Email already registered"}
