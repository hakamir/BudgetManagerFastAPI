from app.domain.errors import ConflictError
from app.models.account import AccountStatus


def ensure_account_can_be_deleted(status: AccountStatus, has_postings: bool) -> None:
    """
    Deleting is only for mistakes: an account with history is archived instead,
    so its postings -- and every balance derived from them -- stay intact.
    """
    if status == AccountStatus.ARCHIVED:
        raise ConflictError("Archived account cannot be deleted")

    if has_postings:
        raise ConflictError("Account has postings and cannot be deleted")
