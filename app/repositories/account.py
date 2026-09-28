from datetime import timezone, datetime
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette import status

from app.models import Account, AccountHolder, Posting
from app.repositories.filters import accessible_account
from app.schemas.account import AccountCreate
from app.repositories.common import _resolve_account
from app.models.account import AccountStatus


def serialize_account(account: Account) -> dict:
    """Nested form, shared with the transaction repository, hence public."""
    return {
        "public_id": account.public_id,
        "label": account.label,
        "currency": account.currency,
        "status": account.status,
        "archived_at": account.archived_at,
    }


def _serialize_with_balance(account: Account, posted: Decimal) -> dict:
    return {
        **serialize_account(account),
        "initial_balance": account.initial_balance,
        "balance": account.initial_balance + posted,
        "created_at": account.created_at,
    }


def _posted_totals():
    """Sum of postings per account, as a subquery rather than a per-account query:
    an outer join keeps listing N accounts to one round trip. Matches
    ix_postings_account_transaction on its leading column."""
    return (
        select(
            Posting.account_id.label("account_id"),
            func.sum(Posting.amount).label("posted"),
        )
        .where(Posting.account_id.is_not(None))
        .group_by(Posting.account_id)
        .subquery()
    )


def get_owned_account(db: Session, user_id: int, public_id: UUID) -> Account:
    """
    404 and never 403: someone else's account must not be distinguishable from
    one that does not exist.
    """
    account = db.scalar(
        select(Account)
        .where(Account.public_id == public_id)
        .where(accessible_account(user_id))
    )

    if account is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found",
        )

    return account


def create_account(db: Session, user_id: int, payload: AccountCreate) -> dict:
    account = Account(
        label=payload.label,
        currency=payload.currency,
        initial_balance=payload.initial_balance,
    )

    # The holder row is what makes the account reachable by its creator; without
    # it the account exists but accessible_account() would never match it.
    account.holders.append(AccountHolder(user_id=user_id))

    db.add(account)
    db.commit()
    db.refresh(account)

    # A brand new account has no postings, so its balance is its initial balance.
    return _serialize_with_balance(account, Decimal("0"))


def list_accounts(db: Session, user_id: int, status: AccountStatus = AccountStatus.ACTIVE) -> list[dict]:
    totals = _posted_totals()

    rows = db.execute(
        select(Account, func.coalesce(totals.c.posted, 0))
        .outerjoin(totals, totals.c.account_id == Account.id)
        .where(
            accessible_account(user_id),
            Account.status == status,
        )
        .order_by(Account.id)
    ).all()

    return [_serialize_with_balance(account, posted) for account, posted in rows]


def delete_account_by_id(db: Session, user_id: int, public_id: UUID) -> None:
    account = _resolve_account(db, user_id, public_id)

    if account.status == AccountStatus.ARCHIVED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Archived account cannot be deleted")

    has_postings = db.scalar(select(Posting.id).where(Posting.account_id == account.id).limit(1)) is not None

    if has_postings:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Account has postings and cannot be deleted")

    db.delete(account)
    db.commit()


def archive_account_by_id(db: Session, user_id: int, public_id: UUID) -> None:
    account = _resolve_account(db, user_id, public_id)

    if account.status == AccountStatus.ARCHIVED:
        return

    account.status = AccountStatus.ARCHIVED
    account.archived_at = datetime.now(timezone.utc)

    db.commit()