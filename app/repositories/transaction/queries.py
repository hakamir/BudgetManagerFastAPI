from datetime import date
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from app.domain.errors import NotFoundError
from app.models import Transaction, Posting, Category, CategoryGroup, Account
from app.repositories.access import can_access_transaction
from app.schemas.responses.transactions import TransactionListResponse
from app.schemas.transaction import TransactionOut
from app.serializers.transactions import serialize_transaction, serialize_transactions


def transaction_load_options() -> tuple[ORMOption, ...]:
    """Everything serialize_transaction reads, loaded upfront instead of lazily per transaction."""
    category = selectinload(Transaction.postings).joinedload(Posting.category)
    return (
        selectinload(Transaction.postings).joinedload(Posting.account),
        category.joinedload(Category.group),
        category.joinedload(Category.translations),
        category.joinedload(Category.icon),
        selectinload(Transaction.recurring_transaction),
    )


def get_accessible_transaction(db: Session, user_id: int, public_id: UUID) -> Transaction:
    """
    Not found and never forbidden: someone else's transaction must not be
    distinguishable from one that does not exist.
    """
    transaction = db.scalar(
        select(Transaction)
        .where(Transaction.public_id == public_id, can_access_transaction(user_id))
        .options(*transaction_load_options())
    )

    if transaction is None:
        raise NotFoundError("Transaction not found")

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
) -> TransactionListResponse:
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

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0

    transactions = db.scalars(
        query
        .options(*transaction_load_options())
        .order_by(Transaction.booked_on.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return TransactionListResponse(
        locale=locale, total=total, limit=limit, offset=offset, items=serialize_transactions(transactions, locale),
    )


def get_transaction(db: Session, user_id: int, public_id: UUID, locale: str) -> TransactionOut:
    return serialize_transaction(get_accessible_transaction(db, user_id, public_id), locale)
