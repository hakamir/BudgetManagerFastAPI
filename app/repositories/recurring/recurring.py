from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.category import Category
from app.models.recurring import RecurringPosting, RecurringTransaction, RecurringTransactionRevision
from app.models.transaction import TransactionKind
from app.repositories.recurring.queries import build_filters
from app.repositories.recurring.resolvers import build_recurring_transaction, get_accessible_recurring, \
    delete_transactions_for_recurring, _apply_structural_fields, \
    _build_postings, sync_schedule
from app.schemas.recurring import (
    RecurringRevisionCorrect,
    RecurringRevisionCreate,
    RecurringTransactionCreate,
    RecurringTransactionListResponse,
    RecurringTransactionRead,
    RecurringTransactionStructuralUpdate,
)
from app.domain.revisions import sort_revisions
from app.serializers.recurring import serialize_recurring
from app.repositories.recurring import revisions as revision_repo


def list_recurring(
        db: Session,
        user_id: int,
        locale: str,
        limit: int,
        offset: int,
        account: UUID | None,
        is_active: bool | None,
        kind: TransactionKind | None,
        category_group_public_ids: list[UUID] | None,
        next_run_from: date | None,
        next_run_to: date | None,
) -> RecurringTransactionListResponse:
    conditions = build_filters(
        user_id, account, is_active, kind, category_group_public_ids, next_run_from, next_run_to
    )

    total = db.scalar(select(func.count(RecurringTransaction.id)).where(*conditions)) or 0

    stmt = (
        select(RecurringTransaction)
        .where(*conditions)
        .options(
            selectinload(RecurringTransaction.postings).selectinload(RecurringPosting.account),
            selectinload(RecurringTransaction.postings)
            .selectinload(RecurringPosting.category)
            .selectinload(Category.translations),
            selectinload(RecurringTransaction.postings).selectinload(RecurringPosting.attributed_to),
        )
        .order_by(RecurringTransaction.next_run_on.asc(), RecurringTransaction.id.asc())
        .limit(limit)
        .offset(offset)
    )
    items = db.scalars(stmt).all()

    return RecurringTransactionListResponse(
        items=[serialize_recurring(rt, locale) for rt in items],
        total=total,
        limit=limit,
        offset=offset,
    )


def create_recurring(
        db: Session,
        user_id: int,
        payload: RecurringTransactionCreate,
        locale: str,
) -> RecurringTransactionRead:
    recurring = build_recurring_transaction(db, user_id, payload)
    db.add(recurring)
    revision_repo.seed_initial_revision(user_id, recurring, payload)
    db.flush()

    sync_schedule(db, recurring, today=date.today(), generate_backfill=payload.generate_previous_transactions)

    db.commit()
    db.refresh(recurring)
    return serialize_recurring(recurring, locale)


def list_recurring_revisions(db: Session, user_id: int, public_id: UUID) -> list[RecurringTransactionRevision]:
    recurring = get_accessible_recurring(db, user_id, public_id)
    return sort_revisions(recurring.revisions)


def create_recurring_revision(
        db: Session,
        user_id: int,
        public_id: UUID,
        payload: RecurringRevisionCreate,
        locale: str,
) -> RecurringTransactionRead:
    recurring = get_accessible_recurring(db, user_id, public_id)
    revision_repo.add_revision(db, user_id, recurring, effective_from=payload.effective_from, amount=payload.amount)
    sync_schedule(db, recurring, today=date.today(), generate_backfill=payload.generate_previous_transactions)
    db.commit()
    db.refresh(recurring)
    return serialize_recurring(recurring, locale)


def correct_recurring_revision(
        db: Session,
        user_id: int,
        public_id: UUID,
        revision_id: UUID,
        payload: RecurringRevisionCorrect,
        locale: str,
) -> RecurringTransactionRead:
    recurring = get_accessible_recurring(db, user_id, public_id)
    revision_repo.correct_revision(
        recurring, revision_id, effective_from=payload.effective_from, amount=payload.amount,
    )
    sync_schedule(db, recurring, today=date.today(), generate_backfill=False)
    db.commit()
    db.refresh(recurring)
    return serialize_recurring(recurring, locale)


def delete_recurring_revision(
        db: Session,
        user_id: int,
        public_id: UUID,
        revision_id: UUID,
        locale: str,
) -> RecurringTransactionRead:
    recurring = get_accessible_recurring(db, user_id, public_id)
    revision_repo.delete_revision(recurring, revision_id)
    db.flush()
    sync_schedule(db, recurring, today=date.today(), generate_backfill=False)
    db.commit()
    db.refresh(recurring)
    return serialize_recurring(recurring, locale)


def update_recurring_structural(
        db: Session,
        user_id: int,
        public_id: UUID,
        payload: RecurringTransactionStructuralUpdate,
        locale: str,
) -> RecurringTransactionRead:
    recurring = get_accessible_recurring(db, user_id, public_id)
    _apply_structural_fields(recurring, payload)
    recurring.postings = _build_postings(db, user_id, payload)
    sync_schedule(db, recurring, today=date.today(), generate_backfill=payload.generate_previous_transactions)
    db.commit()
    db.refresh(recurring)
    return serialize_recurring(recurring, locale)


def delete_recurring(db: Session, user_id: int, delete_transactions: bool, public_id: UUID) -> None:
    recurring = get_accessible_recurring(db, user_id, public_id)
    if delete_transactions:
        delete_transactions_for_recurring(db, recurring)
    db.delete(recurring)
    db.commit()
