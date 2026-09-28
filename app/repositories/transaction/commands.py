from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Transaction
from app.repositories.transaction.postings import _build_postings, _replace_postings
from app.repositories.transaction.queries import get_accessible_transaction
from app.serializers.transactions import serialize_transaction, serialize_transactions
from app.schemas.transaction import TransactionCreate, TransactionOut, TransactionReplace


def _build_transaction(db: Session, user_id: int, item: TransactionCreate) -> Transaction:
    return Transaction(
        created_by_id=user_id,
        kind=item.kind,
        currency=item.currency,
        label=item.label,
        description=item.description,
        booked_on=item.booked_on,
        postings=_build_postings(db, user_id, item),
    )


def create_transaction(db: Session, user_id: int, payload: list[TransactionCreate], locale: str) -> list[TransactionOut]:
    transactions = [_build_transaction(db, user_id, item) for item in payload]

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
    transaction = get_accessible_transaction(db, user_id, public_id)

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
    transaction = get_accessible_transaction(db, user_id, public_id)

    db.delete(transaction)
    db.commit()