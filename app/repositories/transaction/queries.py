from datetime import date
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from starlette import status

from app.models import Transaction, Posting, Category, CategoryGroup, Account
from app.repositories.access import can_access_transaction
from app.repositories.transaction.serializers import _transaction_options, _serialize


def _get_owned(db: Session, user_id: int, public_id: UUID) -> Transaction:
    """
    404 and never 403: someone else's transaction must not be distinguishable
    from one that does not exist.
    """
    transaction = db.scalar(
        select(Transaction)
        .where(Transaction.public_id == public_id)
        .where(can_access_transaction(user_id))
        .options(*_transaction_options())
    )

    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )

    return transaction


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
) -> dict:
    conditions = [can_access_transaction(user_id)]

    if booked_from is not None:
        conditions.append(Transaction.booked_on >= booked_from)

    if booked_to is not None:
        conditions.append(Transaction.booked_on <= booked_to)

    if category_group_public_ids:
        conditions.append(
            select(Posting.id)
            .join(Category, Posting.category_id == Category.id)
            .join(CategoryGroup, Category.group_id == CategoryGroup.id)
            .where(
                Posting.transaction_id == Transaction.id,
                CategoryGroup.public_id.in_(category_group_public_ids),
            )
            .exists()
        )

    if account is not None:
        conditions.append(
            select(Posting.id)
            .join(Account, Posting.account_id == Account.id)
            .where(
                Posting.transaction_id == Transaction.id,
                Account.public_id == account,
            )
            .exists()
        )

    query = select(Transaction).where(*conditions)

    total = db.scalar(select(func.count()).select_from(query.subquery()))

    transactions = db.scalars(
        query
        .options(*_transaction_options())
        .order_by(Transaction.booked_on.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return {
        "locale": locale,
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_serialize(transaction, locale) for transaction in transactions],
    }

def get_transaction(db: Session, user_id: int, public_id: UUID, locale: str) -> dict:
    return _serialize(_get_owned(db, user_id, public_id), locale)