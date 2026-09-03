from datetime import date
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload
from starlette import status

from app.models import Category, Transaction, CategoryGroup
from app.repositories.category import serialize_category
from app.repositories.filters import accessible_category
from app.schemas.transaction import TransactionCreate, TransactionReplace

# A transaction cannot be hidden from its owner just because its category has no
# translation in the requested locale, so the serializer falls back to English.
FALLBACK_LOCALE = "en"

# Nullable in the payload only because TransactionUpdate is partial -- an
# explicit null on any of these would hit a NOT NULL constraint.
NON_NULLABLE_FIELDS = ("category_public_id", "amount", "label", "booked_on")


def _category_options():
    return (
        selectinload(Transaction.category).selectinload(Category.translations),
        selectinload(Transaction.category).selectinload(Category.icon),
        # The direction of the amount lives on the group, not the category.
        selectinload(Transaction.category).selectinload(Category.group),
    )


def _serialize(transaction: Transaction, locale: str) -> dict:
    return {
        "public_id": transaction.public_id,
        "amount": transaction.amount,
        "direction": transaction.category.group.type,
        "currency": transaction.currency,
        "label": transaction.label,
        "description": transaction.description,
        "booked_on": transaction.booked_on,
        "category": serialize_category(transaction.category, locale, FALLBACK_LOCALE),
        "created_at": transaction.created_at,
        "updated_at": transaction.updated_at,
    }


def _get_owned(db: Session, user_id: int, public_id: UUID) -> Transaction:
    """
    404 and never 403: someone else's transaction must not be distinguishable
    from one that does not exist.
    """
    transaction = db.scalar(
        select(Transaction)
        .where(Transaction.public_id == public_id)
        .where(Transaction.owner_id == user_id)
        .options(*_category_options())
    )

    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )

    return transaction


def _resolve_category(db: Session, user_id: int, category_public_id: UUID) -> Category:
    """
    Resolves a category the user may actually use -- system, or one of their own.
    Without this filter a user could attach a transaction to someone else's
    private category.
    """
    category = db.scalar(
        select(Category)
        .where(Category.public_id == category_public_id)
        .where(accessible_category(user_id))
    )

    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    return category


def list_transactions(
        db: Session,
        user_id: int,
        locale: str,
        limit: int,
        offset: int,
        booked_from: date | None = None,
        booked_to: date | None = None,
        category_group_public_ids: list[UUID] | None = None,
) -> dict:
    conditions = [Transaction.owner_id == user_id]

    if booked_from is not None:
        conditions.append(Transaction.booked_on >= booked_from)

    if booked_to is not None:
        conditions.append(Transaction.booked_on <= booked_to)

    if category_group_public_ids:
        conditions.append(
            CategoryGroup.public_id.in_(category_group_public_ids)
        )

    query = (
        select(Transaction)
        .join(Transaction.category)
        .join(Category.group)
        .where(*conditions)
    )

    total = db.scalar(
        select(func.count())
        .select_from(Transaction)
        .join(Transaction.category)
        .join(Category.group)
        .where(*conditions)
    )

    transactions = db.scalars(
        query
        .options(*_category_options())
        # Matches ix_transactions_owner_booked_on. The id tiebreak keeps paging
        # stable when several transactions share a date.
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


def create_transaction(db: Session, user_id: int, payload: list[TransactionCreate], locale: str) -> list[dict]:
    transactions = []

    for item in payload:
        category = _resolve_category(db, user_id, item.category_public_id)

        transactions.append(
            Transaction(
                owner_id=user_id,
                category_id=category.id,
                amount=item.amount,
                label=item.label,
                description=item.description,
                booked_on=item.booked_on,
            )
        )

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

    # exclude_unset so an omitted field is left alone, while an explicit null on
    # `description` clears the note.
    changes = payload.model_dump(exclude_unset=True)

    nulled = [field for field in NON_NULLABLE_FIELDS if field in changes and changes[field] is None]
    if nulled:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"These fields cannot be null: {', '.join(nulled)}",
        )

    if "category_public_id" in changes:
        category = _resolve_category(db, user_id, changes.pop("category_public_id"))
        transaction.category_id = category.id

    for field, value in changes.items():
        setattr(transaction, field, value)

    db.commit()
    db.refresh(transaction)

    return _serialize(transaction, locale)


def delete_transaction(db: Session, user_id: int, public_id: UUID) -> None:
    transaction = _get_owned(db, user_id, public_id)

    db.delete(transaction)
    db.commit()
