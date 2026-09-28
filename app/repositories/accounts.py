from collections.abc import Iterable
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


def get_accessible_accounts(db: Session, user_id: int, public_ids: Iterable[UUID]) -> dict[UUID, Account]:
    """get_accessible_account for a batch, in one query: one missing or inaccessible account rejects them all."""
    wanted = set(public_ids)
    if not wanted:
        return {}

    accounts = db.scalars(select(Account).where(Account.public_id.in_(wanted), can_access_account(user_id))).all()

    if len(accounts) != len(wanted):
        raise NotFoundError("Account not found")

    return {account.public_id: account for account in accounts}


def _posted_total_expr():
    """Sum of the postings of the outer query's account, zero when it has none.

    Correlated rather than a grouped subquery joined on account_id: PostgreSQL
    cannot push the join condition into a GROUP BY, so the grouped form summed
    the postings of every account in the database before keeping the user's.
    Correlated, each accessible account is one range scan of
    ix_postings_account_transaction, in the same round trip."""
    return (
        select(func.coalesce(func.sum(Posting.amount), 0))
        .where(Posting.account_id == Account.id)
        .correlate(Account)
        .scalar_subquery()
    )


def load_accounts_with_posted_totals(db: Session, user_id: int, status: AccountStatus) -> list[tuple[Account, Decimal]]:
    """Accessible accounts in `status`, each with the sum of its postings (zero when it has none)."""
    rows = db.execute(
        select(Account, _posted_total_expr())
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
