from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Posting, Transaction, TransactionKind
from app.domain.ledger import ensure_kind_matches_group_type, posting_amounts, transfer_amounts
from app.repositories.accounts import get_accessible_account
from app.repositories.category.category import get_accessible_category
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
    """Expense/income legs; the signs come from domain.ledger."""
    category = get_accessible_category(db, user_id, category_public_id)
    ensure_kind_matches_group_type(kind, category.group.type)
    account = get_accessible_account(db, user_id, account_public_id)
    account_amount, category_amount = posting_amounts(kind, amount)

    return [
        Posting(category_id=category.id, amount=category_amount, currency=currency),
        Posting(account_id=account.id, amount=account_amount, currency=currency),
    ]


def _build_transfer_postings(db: Session, user_id: int, amount: Decimal, currency: str, account_public_id: UUID,
                             counterparty_account_public_id: UUID,
                             ) -> list[Posting]:
    """Transfer legs; the signs come from domain.ledger."""
    source = get_accessible_account(db, user_id, account_public_id)
    destination = get_accessible_account(db, user_id, counterparty_account_public_id)
    source_amount, destination_amount = transfer_amounts(amount)

    return [
        Posting(account_id=source.id, amount=source_amount, currency=currency),
        Posting(account_id=destination.id, amount=destination_amount, currency=currency),
    ]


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
