from collections.abc import Sequence, Collection
from datetime import date
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from app.domain.errors import NotFoundError
from app.models import Transaction, Posting, Category, CategoryGroup, Account, SharingGroup, SharingIncomeAllocation
from app.repositories.access import can_access_transaction, can_view_group_transaction


def transaction_load_options() -> tuple[ORMOption, ...]:
    """Everything serialize_transaction reads, loaded upfront instead of lazily per transaction."""
    category = selectinload(Transaction.postings).joinedload(Posting.category)
    account = selectinload(Transaction.postings).joinedload(Posting.account)
    return (
        account,
        account.selectinload(Account.holders),
        selectinload(Transaction.postings).joinedload(Posting.attributed_to),
        category.joinedload(Category.group),
        category.joinedload(Category.translations),
        category.joinedload(Category.icon),
        selectinload(Transaction.recurring_transaction),
        selectinload(Transaction.sharing_group),
        selectinload(Transaction.sharing_settlement),
        selectinload(Transaction.sharing_income_allocations).selectinload(SharingIncomeAllocation.group),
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


def load_transactions(db: Session, ids: Sequence[int]) -> dict[int, Transaction]:
    """
    Transactions by internal id, with everything the serializers read, in one
    round of queries. No access check: `ids` come from a query that already
    applied one, or from transactions just created.

    populate_existing: this query refreshes objects already in the session (created, then expired by the commit)
    instead of one refresh each.
    """
    if not ids:
        return {}

    transactions = db.scalars(
        select(Transaction)
        .where(Transaction.id.in_(ids))
        .options(*transaction_load_options())
        .execution_options(populate_existing=True)
    ).all()
    return {transaction.id: transaction for transaction in transactions}


def load_transaction_page(
        db: Session,
        user_id: int,
        limit: int,
        offset: int,
        *,
        account: UUID | None = None,
        booked_from: date | None = None,
        booked_to: date | None = None,
        category_group_public_ids: list[UUID] | None = None,
        sharing_group: UUID | None = None,
) -> tuple[int, Sequence[Transaction]]:
    """(total matching the filters, page of transactions), most recent first."""
    if sharing_group is None:
        conditions = [can_access_transaction(user_id)]
    else:
        conditions = [
            can_view_group_transaction(user_id),
            Transaction.sharing_group.has(SharingGroup.public_id == sharing_group),
        ]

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

    return total, transactions


def get_accessible_transactions(
        db: Session, user_id: int, public_ids: Collection[UUID], *, for_update: bool = False,
) -> list[Transaction]:
    """
    Transactions in the order of `public_ids`, with their postings. All or nothing: one missing or
    inaccessible transaction is a 404 for the whole batch. Locked in id order when `for_update`.
    """
    wanted = list(dict.fromkeys(public_ids))
    stmt = (
        select(Transaction)
        .where(Transaction.public_id.in_(wanted), can_access_transaction(user_id))
        .options(selectinload(Transaction.postings))
        .order_by(Transaction.id)
        .execution_options(populate_existing=True)
    )
    if for_update:
        stmt = stmt.with_for_update(of=Transaction)

    found = {transaction.public_id: transaction for transaction in db.scalars(stmt)}
    if len(found) != len(wanted):
        raise NotFoundError("Transaction not found")
    return [found[public_id] for public_id in wanted]
