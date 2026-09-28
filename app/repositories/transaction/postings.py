from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Posting, Transaction, TransactionKind
from app.repositories.common import _resolve_account, _resolve_category, _signed_amounts
from app.schemas.transaction import TransactionCreate, TransactionEntryWrite, TransactionTransferWrite


def _build_entry_postings(
        db: Session,
        user_id: int,
        kind: TransactionKind,
        amount: Decimal,
        currency: str,
        account_public_id: UUID,
        category_public_id: UUID,
) -> list[Posting]:
    """The only place that knows how to sign an expense/income's two legs --
    called by both create and update so neither can drift from the other."""
    category = _resolve_category(db, user_id, category_public_id, kind)
    account = _resolve_account(db, user_id, account_public_id)
    account_amount, category_amount = _signed_amounts(kind, amount)

    return [
        Posting(category_id=category.id, amount=category_amount, currency=currency),
        Posting(account_id=account.id, amount=account_amount, currency=currency),
    ]


def _build_transfer_postings(db: Session, user_id: int, amount: Decimal, currency: str, account_public_id: UUID,
                             counterparty_account_public_id: UUID,
                             ) -> list[Posting]:
    """The only place that knows how to sign a transfer's two legs."""
    source = _resolve_account(db, user_id, account_public_id)
    destination = _resolve_account(db, user_id, counterparty_account_public_id)

    return [
        Posting(account_id=source.id, amount=-amount, currency=currency),
        Posting(account_id=destination.id, amount=amount, currency=currency),
    ]


def _category_posting(transaction: Transaction) -> Posting:
    return next(posting for posting in transaction.postings if posting.category_id is not None)


def _build_postings(db: Session, user_id: int, item: TransactionCreate) -> list[Posting]:
    """Dispatches on the payload shape: create and replace share it, so both sign legs the same way."""
    match item:
        case TransactionTransferWrite():
            return _build_transfer_postings(
                db, user_id, item.amount, item.currency, item.from_account_public_id, item.to_account_public_id,
            )
        case TransactionEntryWrite():
            return _build_entry_postings(
                db, user_id, item.kind, item.amount, item.currency, item.account_public_id, item.category_public_id,
            )
        case _:
            raise ValueError(f"Unsupported payload type: {type(item)}")


def _replace_postings(db: Session, user_id: int, transaction: Transaction, item: TransactionCreate) -> None:
    """
    kind, amount, account(s) and category define the whole posting set together:
    changing one can change the shape (a transfer has no category posting, an
    expense/income has no counterparty). Rebuilding from scratch avoids
    reasoning about transitions between shapes.
    """
    # Built first: a 404/422 while resolving must not leave the transaction without postings.
    postings = _build_postings(db, user_id, item)

    # cascade="all, delete-orphan" on Transaction.postings: clearing the
    # collection deletes the old rows on flush.
    transaction.postings.clear()
    transaction.postings.extend(postings)
