from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.domain.accounts import ensure_account_can_be_deleted
from app.models.account import AccountStatus
from app.repositories import accounts as account_repo
from app.schemas.account import AccountCreate, AccountOut
from app.serializers.accounts import serialize_account


def list_accounts(db: Session, user_id: int, status: AccountStatus = AccountStatus.ACTIVE) -> list[AccountOut]:
    rows = account_repo.load_accounts_with_posted_totals(db, user_id, status)
    return [serialize_account(account, posted) for account, posted in rows]


def create_account(db: Session, user_id: int, payload: AccountCreate) -> AccountOut:
    account = account_repo.add_account(db, user_id, payload)
    db.commit()
    db.refresh(account)

    # A brand new account has no postings, so its balance is its initial balance.
    return serialize_account(account, Decimal("0"))


def delete_account(db: Session, user_id: int, public_id: UUID) -> None:
    account = account_repo.get_accessible_account(db, user_id, public_id)
    ensure_account_can_be_deleted(account.status, account_repo.has_postings(db, account))

    db.delete(account)
    db.commit()


def archive_account(db: Session, user_id: int, public_id: UUID, *, now: datetime | None = None) -> None:
    """Idempotent: archiving an archived account keeps its original archived_at."""
    account = account_repo.get_accessible_account(db, user_id, public_id)

    if account.status == AccountStatus.ARCHIVED:
        return

    account.status = AccountStatus.ARCHIVED
    account.archived_at = now or datetime.now(timezone.utc)
    db.commit()
