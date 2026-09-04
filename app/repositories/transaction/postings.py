from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.orm import Session
from starlette import status

from app.models import TransactionKind, Posting, Transaction
from app.repositories.transaction.resolvers import _resolve_category, _resolve_account
from app.schemas.transaction import TransactionEntryWrite, TransactionTransferWrite


def _signed_amounts(kind: TransactionKind, amount: Decimal) -> tuple[Decimal, Decimal]:
    """Return account_amount, category_amount"""
    if kind == TransactionKind.INCOME:
        return amount, -amount
    if kind == TransactionKind.EXPENSE:
        return -amount, amount
    raise ValueError(f"Unsupported kind for category posting: {kind}")


def _build_entry_postings(db: Session, user_id: int, item: TransactionEntryWrite) -> list[Posting]:
    category = _resolve_category(db, user_id, item.category_public_id, item.kind)
    account = _resolve_account(db, user_id, item.account_public_id)
    account_amount, category_amount = _signed_amounts(item.kind, item.amount)

    return [
        Posting(category_id=category.id, amount=category_amount, currency=item.currency),
        Posting(account_id=account.id, amount=account_amount, currency=item.currency),
    ]


def _build_transfer_postings(db: Session, user_id: int, item: TransactionTransferWrite) -> list[Posting]:
    from_account = _resolve_account(db, user_id, item.from_account_public_id)
    to_account = _resolve_account(db, user_id, item.to_account_public_id)

    return [
        Posting(account_id=from_account.id, amount=-item.amount, currency=item.currency),
        Posting(account_id=to_account.id, amount=item.amount, currency=item.currency),
    ]


def _category_posting(transaction: Transaction) -> Posting:
    return next(posting for posting in transaction.postings if posting.category_id is not None)

def _current_posting_state(transaction: Transaction) -> dict:
    """Reads the existing postings back into the shape of an incoming payload,
    used as a fallback for fields absent from `changes`."""
    category_posting = next((p for p in transaction.postings if p.category_id is not None), None)
    account_postings = [p for p in transaction.postings if p.account_id is not None]

    if transaction.kind is TransactionKind.TRANSFER:
        source = next(p for p in account_postings if p.amount < 0)
        destination = next(p for p in account_postings if p.amount > 0)
        return {
            "kind": transaction.kind,
            "amount": abs(source.amount),
            "account_public_id": source.account.public_id,
            "counterparty_account_public_id": destination.account.public_id,
            "category_public_id": None,
        }

    return {
        "kind": transaction.kind,
        "amount": abs(category_posting.amount),
        "account_public_id": account_postings[0].account.public_id,
        "category_public_id": category_posting.category.public_id,
        "counterparty_account_public_id": None,
    }

def _rebuild_postings(db: Session, user_id: int, transaction: Transaction, changes: dict) -> None:
    """
    kind, amount, category, account and counterparty_account define the whole
    posting set together: changing one can change the shape (a transfer has no
    category posting, an expense/income has no counterparty). Rebuilding from
    scratch avoids reasoning about partial transitions between shapes.
    """
    current = _current_posting_state(transaction)

    kind = changes.get("kind", current["kind"])
    amount = changes.get("amount", current["amount"])
    currency = changes.get("currency", transaction.currency)

    transaction.kind = kind
    transaction.currency = currency

    # cascade="all, delete-orphan" on Transaction.postings: clearing the
    # collection deletes the old rows on flush.
    transaction.postings.clear()

    if kind is TransactionKind.TRANSFER:
        account_public_id = changes.get("account_public_id", current["account_public_id"])
        counterparty_public_id = changes.get(
            "counterparty_account_public_id", current["counterparty_account_public_id"]
        )

        if account_public_id is None or counterparty_public_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A transfer requires account_public_id and counterparty_account_public_id",
            )

        source = _resolve_account(db, user_id, account_public_id)
        destination = _resolve_account(db, user_id, counterparty_public_id)

        transaction.postings.append(Posting(account_id=source.id, amount=-amount, currency=currency))
        transaction.postings.append(Posting(account_id=destination.id, amount=amount, currency=currency))
    else:
        account_public_id = changes.get("account_public_id", current["account_public_id"])
        category_public_id = changes.get("category_public_id", current["category_public_id"])

        if account_public_id is None or category_public_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="An expense or income requires account_public_id and category_public_id",
            )

        account = _resolve_account(db, user_id, account_public_id)
        category = _resolve_category(db, user_id, category_public_id)

        transaction.postings.append(Posting(category_id=category.id, amount=amount, currency=currency))
        transaction.postings.append(Posting(account_id=account.id, amount=-amount, currency=currency))
