from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.category import Category
from app.models.recurring import RecurringPosting, RecurringTransaction
from app.models.transaction import TransactionKind, Transaction
from app.repositories.recurring.queries import build_filters, compute_due_occurrences
from app.repositories.recurring.resolvers import to_recurring_read, build_recurring_transaction, \
    _instantiate_transaction, _resolve_recurring, delete_transactions_for_recurring, _apply_structural_fields, \
    _build_postings
from app.schemas.recurring import RecurringTransactionListResponse, RecurringTransactionCreate, \
    RecurringTransactionRead, RecurringTransactionUpdate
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
        items=[to_recurring_read(rt, locale) for rt in items],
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

    today = date.today()
    due_occurrences, next_run = compute_due_occurrences(
        payload.start_date, payload.interval_unit, payload.interval_count,
        payload.anchor_to_month_end, today, payload.max_occurrences, payload.end_date,
    )

    if payload.generate_previous_transactions and due_occurrences:
        revisions_sorted = revision_repo.list_revisions(recurring)
        for booked_on in due_occurrences:
            db.add(_instantiate_transaction(recurring, booked_on, revisions_sorted))
        recurring.occurrences_generated = len(due_occurrences)
        recurring.last_generated_on = due_occurrences[-1]

    recurring.next_run_on = next_run
    if payload.max_occurrences is not None and recurring.occurrences_generated >= payload.max_occurrences:
        recurring.is_active = False
    if payload.end_date is not None and next_run > payload.end_date:
        recurring.is_active = False

    db.commit()
    db.refresh(recurring)
    return to_recurring_read(recurring, locale)


def list_recurring_revisions(db, user_id, public_id):
    recurring = _resolve_recurring(db, user_id, public_id)
    return revision_repo.list_revisions(recurring)


def correct_recurring_revision(db, user_id, public_id, revision_id, payload):
    recurring = _resolve_recurring(db, user_id, public_id)
    revision = revision_repo.correct_revision(
        recurring,
        revision_id,
        effective_from=payload.effective_from,
        amount=payload.amount,
        currency=payload.currency,
    )
    db.commit()
    db.refresh(revision)
    return revision


def update_recurring(
        db: Session,
        user_id: int,
        public_id: UUID,
        payload: RecurringTransactionUpdate,
        locale: str,
):
    recurring = _resolve_recurring(db, user_id, public_id)

    _apply_structural_fields(recurring, payload)
    recurring.postings = _build_postings(db, user_id, payload)

    if payload.new_revision:
        revision_repo.add_revision(
            db,
            user_id,
            recurring,
            effective_from=payload.revision_effective_from,
            amount=payload.amount,
            currency=payload.currency,
        )

    else:
        current_revision = revision_repo.current_revision(recurring)
        revision_repo.correct_revision(
            recurring,
            revision_repo.current_revision(recurring).public_id,
            amount=payload.amount,
            currency=payload.currency,
            effective_from=payload.revision_effective_from or current_revision.effective_from,
        )

    today = date.today()

    origin_date = revision_repo.first_revision(recurring).effective_from

    due_occurrences, next_run = compute_due_occurrences(
        origin_date,
        payload.interval_unit,
        payload.interval_count,
        payload.anchor_to_month_end,
        today,
        payload.max_occurrences,
        payload.end_date,
    )

    if payload.generate_previous_transactions and due_occurrences:
        already_booked = {
            booked_on for (booked_on,) in (
                db.query(Transaction.booked_on)
                .filter(Transaction.recurring_transaction_id == recurring.id)
                .all()
            )
        }
        new_occurrences = [d for d in due_occurrences if d not in already_booked]

        if new_occurrences:
            revisions_sorted = revision_repo.list_revisions(recurring)
            for booked_on in new_occurrences:
                db.add(_instantiate_transaction(recurring, booked_on, revisions_sorted))
            recurring.occurrences_generated += len(new_occurrences)
            recurring.last_generated_on = new_occurrences[-1]

    recurring.next_run_on = next_run
    recurring.is_active = True
    if payload.max_occurrences is not None and recurring.occurrences_generated >= payload.max_occurrences:
        recurring.is_active = False
    if payload.end_date is not None and next_run > payload.end_date:
        recurring.is_active = False

    db.commit()
    db.refresh(recurring)
    return to_recurring_read(recurring, locale)


def delete_recurring(
        db: Session,
        user_id: int,
        delete_transactions: bool,
        public_id: UUID,
) -> None:
    recurring = _resolve_recurring(db, user_id, public_id)
    if delete_transactions:
        delete_transactions_for_recurring(db, recurring)
    db.delete(recurring)
    db.commit()
