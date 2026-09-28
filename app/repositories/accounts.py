from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.errors import NotFoundError
from app.models import Account, AccountHolder, Posting
from app.models.account import AccountStatus
from app.repositories.access import can_access_account
from app.schemas.account import AccountCreate


def get_accessible_account(db: Session, user_id: int, public_id: UUID) -> Account:
    """
    Not found and never forbidden: someone else's account must not be
    distinguishable from one that does not exist.
    """
    account = db.scalar(select(Account).where(Account.public_id == public_id, can_access_account(user_id)))

    if account is None:
        raise NotFoundError("Account not found")

    return account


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


def load_accounts_with_posted_totals(db: Session, user_id: int, status: AccountStatus) -> list[tuple[Account, Decimal]]:
    """Accessible accounts in `status`, each with the sum of its postings (zero when it has none)."""
    totals = _posted_totals()

    rows = db.execute(
        select(Account, func.coalesce(totals.c.posted, 0))
        .outerjoin(totals, totals.c.account_id == Account.id)
        .where(can_access_account(user_id), Account.status == status)
        .order_by(Account.id)
    ).all()

    return [(account, posted) for account, posted in rows]


def add_account(db: Session, user_id: int, payload: AccountCreate) -> Account:
    account = Account(label=payload.label, currency=payload.currency, initial_balance=payload.initial_balance)

    # The holder row is what makes the account reachable by its creator; without
    # it the account exists but can_access_account() would never match it.
    account.holders.append(AccountHolder(user_id=user_id))

    db.add(account)
    db.flush()
    return account


def holds_any_account(db: Session, user_id: int) -> bool:
    return db.scalar(select(AccountHolder.id).where(AccountHolder.user_id == user_id).limit(1)) is not None


def has_postings(db: Session, account: Account) -> bool:
    return db.scalar(select(Posting.id).where(Posting.account_id == account.id).limit(1)) is not None
