from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from app.domain.ledger import ensure_kind_matches_group_type, posting_amounts, transfer_amounts
from app.domain.transaction_search import parse_search_terms
from app.models import Account, Category, Posting, Transaction
from app.repositories import transaction_search as search_repo
from app.repositories import transactions as transaction_repo
from app.repositories.accounts import get_accessible_accounts
from app.repositories.categories import get_accessible_categories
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


@dataclass(frozen=True)
class _References:
    """Accounts and categories named by a batch of payloads, resolved together."""
    accounts: dict[UUID, Account]
    categories: dict[UUID, Category]


def _resolve_references(db: Session, user_id: int, items: Iterable[TransactionCreate]) -> _References:
    """
    One query for all the accounts and one for all the categories of the batch,
    instead of two per item. Any inaccessible reference rejects the batch.
    """
    account_ids: set[UUID] = set()
    category_ids: set[UUID] = set()
    for item in items:
        match item:
            case TransactionTransferWrite():
                account_ids |= {item.from_account_public_id, item.to_account_public_id}
            case TransactionEntryWrite():
                account_ids.add(item.account_public_id)
                category_ids.add(item.category_public_id)
            case _:
                raise ValueError(f"Unsupported payload type: {type(item)}")

    return _References(
        accounts=get_accessible_accounts(db, user_id, account_ids),
        categories=get_accessible_categories(db, user_id, category_ids),
    )


def _build_postings(references: _References, item: TransactionCreate) -> list[Posting]:
    """Dispatches on the payload shape: create and replace share it, so both sign legs the same way."""
    match item:
        case TransactionTransferWrite():
            source = references.accounts[item.from_account_public_id]
            destination = references.accounts[item.to_account_public_id]
            source_amount, destination_amount = transfer_amounts(item.amount)
            return [
                Posting(account_id=source.id, amount=source_amount, currency=item.currency),
                Posting(account_id=destination.id, amount=destination_amount, currency=item.currency),
            ]
        case TransactionEntryWrite():
            category = references.categories[item.category_public_id]
            ensure_kind_matches_group_type(item.kind, category.group.type)
            account = references.accounts[item.account_public_id]
            account_amount, category_amount = posting_amounts(item.kind, item.amount)
            return [
                Posting(category_id=category.id, amount=category_amount, currency=item.currency),
                Posting(account_id=account.id, amount=account_amount, currency=item.currency),
            ]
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
    postings = _build_postings(_resolve_references(db, user_id, [item]), item)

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
    references = _resolve_references(db, user_id, payload)
    transactions = [
        Transaction(
            created_by_id=user_id,
            kind=item.kind,
            currency=item.currency,
            label=item.label,
            description=item.description,
            booked_on=item.booked_on,
            postings=_build_postings(references, item),
        )
        for item in payload
    ]

    db.add_all(transactions)
    # Ids read before the commit: once it has expired the objects, each read would reload its row.
    db.flush()
    ids = [transaction.id for transaction in transactions]
    db.commit()

    # One reload of the whole batch, relations included, instead of a refresh per transaction followed by lazy
    # loads during serialization.
    loaded = transaction_repo.load_transactions(db, ids)
    return serialize_transactions([loaded[transaction_id] for transaction_id in ids], locale)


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
