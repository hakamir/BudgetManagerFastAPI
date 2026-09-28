from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy import ColumnElement, delete, func, select
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from app.domain.errors import NotFoundError
from app.models import Account, Category, CategoryGroup, RecurringPosting, RecurringTransaction, Transaction, \
    TransactionKind
from app.repositories.access import can_access_recurring

# What serialize_recurring reads, loaded upfront for listings.
RECURRING_LOAD_OPTIONS: tuple[ORMOption, ...] = (
    selectinload(RecurringTransaction.postings).selectinload(RecurringPosting.account),
    selectinload(RecurringTransaction.postings).selectinload(RecurringPosting.category).selectinload(Category.translations),
    selectinload(RecurringTransaction.postings).selectinload(RecurringPosting.attributed_to),
    selectinload(RecurringTransaction.revisions),
)


def get_accessible_recurring(db: Session, user_id: int, public_id: UUID) -> RecurringTransaction:
    recurring = db.scalar(
        select(RecurringTransaction).where(RecurringTransaction.public_id == public_id, can_access_recurring(user_id))
    )

    if recurring is None:
        raise NotFoundError("Recurring transaction not found")

    return recurring


def _matches_account(account_public_id: UUID) -> ColumnElement[bool]:
    return RecurringTransaction.id.in_(
        select(RecurringPosting.recurring_transaction_id)
        .join(Account, RecurringPosting.account_id == Account.id)
        .where(Account.public_id == account_public_id)
    )


def _matches_category_groups(group_public_ids: list[UUID]) -> ColumnElement[bool]:
    return RecurringTransaction.id.in_(
        select(RecurringPosting.recurring_transaction_id)
        .join(Category, RecurringPosting.category_id == Category.id)
        .join(CategoryGroup, Category.group_id == CategoryGroup.id)
        .where(CategoryGroup.public_id.in_(group_public_ids))
    )


def recurring_list_filters(
        user_id: int,
        account: UUID | None = None,
        is_active: bool | None = None,
        kind: TransactionKind | None = None,
        category_group_public_ids: list[UUID] | None = None,
        next_run_from: date | None = None,
        next_run_to: date | None = None,
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = [can_access_recurring(user_id)]

    if account is not None:
        conditions.append(_matches_account(account))
    if is_active is not None:
        conditions.append(RecurringTransaction.is_active.is_(is_active))
    if kind is not None:
        conditions.append(RecurringTransaction.kind == kind)
    if category_group_public_ids:
        conditions.append(_matches_category_groups(category_group_public_ids))
    if next_run_from is not None:
        conditions.append(RecurringTransaction.next_run_on >= next_run_from)
    if next_run_to is not None:
        conditions.append(RecurringTransaction.next_run_on <= next_run_to)

    return conditions


def load_recurring_page(
        db: Session,
        conditions: list[ColumnElement[bool]],
        limit: int,
        offset: int,
) -> tuple[int, Sequence[RecurringTransaction]]:
    """(total matching, page) ordered by next run."""
    total = db.scalar(select(func.count(RecurringTransaction.id)).where(*conditions)) or 0

    items = db.scalars(
        select(RecurringTransaction)
        .where(*conditions)
        .options(*RECURRING_LOAD_OPTIONS)
        .order_by(RecurringTransaction.next_run_on.asc(), RecurringTransaction.id.asc())
        .limit(limit)
        .offset(offset)
    ).all()

    return total, items


def booked_occurrence_dates(db: Session, recurring: RecurringTransaction) -> set[date]:
    """Dates already booked from this rule, so a backfill never books the same occurrence twice."""
    return set(db.scalars(select(Transaction.booked_on).where(Transaction.recurring_transaction_id == recurring.id)))


def delete_generated_transactions(db: Session, recurring: RecurringTransaction) -> None:
    db.execute(delete(Transaction).where(Transaction.recurring_transaction_id == recurring.id))
