from uuid import UUID

from sqlalchemy.orm import Session

from app.models import Transaction, Posting, TransactionKind
from app.repositories.transaction.postings import _build_postings, _replace_postings
from app.repositories.transaction.queries import _get_owned
from app.repositories.common import _resolve_category, _resolve_account, _signed_amounts
from app.repositories.transaction.serializers import _serialize
from app.schemas.transaction import TransactionCreate, TransactionReplace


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
    """Full replacement (PUT): the payload describes the whole transaction, postings included."""
    transaction = _get_owned(db, user_id, public_id)

    _replace_postings(db, user_id, transaction, payload)

    transaction.kind = payload.kind
    transaction.currency = payload.currency
    transaction.label = payload.label
    transaction.description = payload.description
    transaction.booked_on = payload.booked_on

    db.commit()
    db.refresh(transaction)

    return _serialize(transaction, locale)


def delete_transaction(db: Session, user_id: int, public_id: UUID) -> None:
    transaction = _get_owned(db, user_id, public_id)

    db.delete(transaction)
    db.commit()