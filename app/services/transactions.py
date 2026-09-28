from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.domain.ledger import ensure_kind_matches_group_type, posting_amounts, transfer_amounts
from app.domain.transaction_search import parse_search_terms
from app.models import Posting, Transaction, TransactionKind
from app.repositories import transaction_search as search_repo
from app.repositories import transactions as transaction_repo
from app.repositories.accounts import get_accessible_account
from app.repositories.categories import get_accessible_category
from app.schemas.responses.transactions import TransactionListResponse, TransactionSearchResponse
from app.schemas.transaction import (
    TransactionCreate,
    TransactionEntryWrite,
    TransactionOut,
    TransactionReplace,
    TransactionTransferWrite,
)
from app.serializers.transactions import serialize_search_result, serialize_transaction, serialize_transactions


# ---------------------------------------------------------------------------
# Postings
# ---------------------------------------------------------------------------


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


def _build_transfer_postings(
        db: Session,
        user_id: int,
        amount: Decimal,
        currency: str,
        source_public_id: UUID,
        destination_public_id: UUID,
) -> list[Posting]:
    """Transfer legs; the signs come from domain.ledger."""
    source = get_accessible_account(db, user_id, source_public_id)
    destination = get_accessible_account(db, user_id, destination_public_id)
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


# ---------------------------------------------------------------------------
# Use cases
# ---------------------------------------------------------------------------


def list_transactions(
        db: Session,
        user_id: int,
        locale: str,
        limit: int,
        offset: int,
        account: UUID | None = None,
        booked_from: date | None = None,
        booked_to: date | None = None,
        category_group_public_ids: list[UUID] | None = None,
) -> TransactionListResponse:
    total, transactions = transaction_repo.load_transaction_page(
        db, user_id, limit, offset,
        account=account, booked_from=booked_from, booked_to=booked_to,
        category_group_public_ids=category_group_public_ids,
    )
    return TransactionListResponse(
        locale=locale, total=total, limit=limit, offset=offset, items=serialize_transactions(transactions, locale),
    )


def search_transactions(
        db: Session,
        user_id: int,
        q: str,
        locale: str,
        limit: int,
        offset: int,
) -> TransactionSearchResponse:
    terms = parse_search_terms(q)
    total, page = search_repo.load_search_page(db, user_id, terms, locale, limit, offset) if terms else (0, [])

    return TransactionSearchResponse(
        locale=locale, query=q, total=total, limit=limit, offset=offset,
        items=[serialize_search_result(transaction, locale, matched) for transaction, matched in page],
    )


def get_transaction(db: Session, user_id: int, public_id: UUID, locale: str) -> TransactionOut:
    return serialize_transaction(transaction_repo.get_accessible_transaction(db, user_id, public_id), locale)


def create_transactions(
        db: Session,
        user_id: int,
        payload: list[TransactionCreate],
        locale: str,
) -> list[TransactionOut]:
    """All or nothing: one inaccessible account or category rejects the whole batch."""
    transactions = [
        Transaction(
            created_by_id=user_id,
            kind=item.kind,
            currency=item.currency,
            label=item.label,
            description=item.description,
            booked_on=item.booked_on,
            postings=_build_postings(db, user_id, item),
        )
        for item in payload
    ]

    db.add_all(transactions)
    db.commit()

    for transaction in transactions:
        db.refresh(transaction)

    return serialize_transactions(transactions, locale)


def update_transaction(
        db: Session,
        user_id: int,
        public_id: UUID,
        payload: TransactionReplace,
        locale: str,
) -> TransactionOut:
    """Full replacement (PUT): the payload describes the whole transaction, postings included."""
    transaction = transaction_repo.get_accessible_transaction(db, user_id, public_id)

    _replace_postings(db, user_id, transaction, payload)
    transaction.kind = payload.kind
    transaction.currency = payload.currency
    transaction.label = payload.label
    transaction.description = payload.description
    transaction.booked_on = payload.booked_on

    db.commit()
    db.refresh(transaction)
    return serialize_transaction(transaction, locale)


def delete_transaction(db: Session, user_id: int, public_id: UUID) -> None:
    db.delete(transaction_repo.get_accessible_transaction(db, user_id, public_id))
    db.commit()
