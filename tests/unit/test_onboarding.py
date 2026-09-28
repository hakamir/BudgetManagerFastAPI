import pytest

from app.domain.onboarding import is_profile_complete


@pytest.mark.parametrize(
    ("firstname", "lastname", "expected"),
    [
        ("Ada", "Lovelace", True),
        ("Ada", None, False),
        (None, "Lovelace", False),
        ("Ada", "   ", False),
        ("", "Lovelace", False),
    ],
)
def test_is_profile_complete(firstname, lastname, expected):
    assert is_profile_complete(firstname, lastname) is expected
