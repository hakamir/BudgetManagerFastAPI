# Nullable in the payload only because TransactionUpdate is partial -- an
# explicit null on any of these would hit a NOT NULL constraint.
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session
from starlette import status

from app.models import Transaction, Posting, TransactionKind
from app.repositories.transaction.postings import _build_transfer_postings, _build_entry_postings, _signed_amounts, \
    _rebuild_postings
from app.repositories.transaction.queries import _get_owned
from app.repositories.transaction.resolvers import _resolve_category, _resolve_account
from app.repositories.transaction.serializers import _serialize
from app.schemas.transaction import TransactionCreate, TransactionTransferWrite, TransactionEntryWrite, TransactionReplace

NON_NULLABLE_FIELDS = ("category_public_id", "amount", "label", "booked_on")

POSTING_FIELDS = {
    "kind", "amount", "currency",
    "category_public_id", "account_public_id", "counterparty_account_public_id",
}

def _build_transaction(db: Session, user_id: int, item: TransactionCreate) -> Transaction:
    match item:
        case TransactionTransferWrite():
            postings = _build_transfer_postings(
                db, user_id, item.amount, item.currency,
                item.from_account_public_id, item.to_account_public_id,
            )
        case TransactionEntryWrite():
            postings = _build_entry_postings(
                db, user_id, item.kind, item.amount, item.currency,
                item.account_public_id, item.category_public_id,
            )
        case _:
            raise ValueError(f"Unsupported payload type: {type(item)}")

    return Transaction(
        created_by_id=user_id,
        kind=item.kind,
        currency=item.currency,
        label=item.label,
        description=item.description,
        booked_on=item.booked_on,
        postings=postings,
    )

def create_transaction(db: Session, user_id: int, payload: list[TransactionCreate], locale: str) -> list[dict]:
    transactions = []

    for item in payload:
        if item.kind == TransactionKind.TRANSFER:
            from_account = _resolve_account(db, user_id, item.from_account_public_id)
            to_account = _resolve_account(db, user_id, item.to_account_public_id)

            transaction = Transaction(
                created_by_id=user_id,
                kind=item.kind,
                currency=item.currency,
                label=item.label,
                description=item.description,
                booked_on=item.booked_on,
                postings=[
                    Posting(
                        account_id=from_account.id,
                        amount=-item.amount,
                        currency=item.currency
                    ),
                    Posting(
                        account_id=to_account.id,
                        amount=item.amount,
                        currency=item.currency
                    )
                ]

            )
        else:
            category = _resolve_category(db, user_id, item.category_public_id, item.kind)
            account = _resolve_account(db, user_id, item.account_public_id)

            account_amount, category_amount = _signed_amounts(item.kind, item.amount)

            transaction = Transaction(
                created_by_id=user_id,
                kind=item.kind,
                currency=item.currency,
                label=item.label,
                description=item.description,
                booked_on=item.booked_on,
                postings=[
                    Posting(
                        category_id=category.id,
                        amount=category_amount,
                        currency=item.currency
                    ),
                    Posting(
                        account_id=account.id,
                        amount=account_amount,
                        currency=item.currency
                    ),
                ],
            )

        transactions.append(transaction)

    db.add_all(transactions)
    db.commit()

    for transaction in transactions:
        db.refresh(transaction)

    return [_serialize(transaction, locale) for transaction in transactions]


def update_transaction(
        db: Session,
        user_id: int,
        public_id: UUID,
        payload: TransactionReplace,
        locale: str,
) -> dict:
    transaction = _get_owned(db, user_id, public_id)

    changes = payload.model_dump(exclude_unset=True)

    nulled = [field for field in NON_NULLABLE_FIELDS if field in changes and changes[field] is None]
    if nulled:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"These fields cannot be null: {', '.join(nulled)}",
        )

    if POSTING_FIELDS & changes.keys():
        _rebuild_postings(db, user_id, transaction, changes)

    for field in ("label", "description", "booked_on"):
        if field in changes:
            setattr(transaction, field, changes[field])

    db.commit()
    db.refresh(transaction)

    return _serialize(transaction, locale)


def delete_transaction(db: Session, user_id: int, public_id: UUID) -> None:
    transaction = _get_owned(db, user_id, public_id)

    db.delete(transaction)
    db.commit()