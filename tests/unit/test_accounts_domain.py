import pytest

from app.domain.accounts import ensure_account_can_be_deleted
from app.domain.errors import ConflictError
from app.models.account import AccountStatus


def test_unused_active_account_can_be_deleted():
    ensure_account_can_be_deleted(AccountStatus.ACTIVE, has_postings=False)


@pytest.mark.parametrize(
    ("status", "has_postings"),
    [(AccountStatus.ARCHIVED, False), (AccountStatus.ACTIVE, True), (AccountStatus.ARCHIVED, True)],
)
def test_archived_or_used_account_cannot_be_deleted(status, has_postings):
    with pytest.raises(ConflictError):
        ensure_account_can_be_deleted(status, has_postings)
