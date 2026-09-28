from datetime import date
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from starlette import status

from app.models.category import Category
from app.schemas.recurring import (
    RecurringEntryStructuralUpdate,
    RecurringEntryWrite,
    RecurringPostingRead,
    RecurringTransactionRead,
    RecurringTransferStructuralUpdate,
    RecurringTransferWrite,
)
from app.domain.ledger import TRANSFER_SIGNS, posting_signs
from app.repositories.common import _resolve_account, _resolve_category
from app.models.recurring import RecurringPosting, RecurringTransaction, RecurringTransactionRevision
from app.models.transaction import TransactionKind, Transaction, Posting
from app.domain.recurrence import due_occurrences, ensure_end_date_not_before_start
from app.domain.revisions import initial_revision, revision_at
from app.repositories.recurring.queries import visible_to_user

# Creation and structural update payloads both carry the full recurring definition.
type RecurringDefinition = (
        RecurringEntryWrite | RecurringTransferWrite | RecurringEntryStructuralUpdate | RecurringTransferStructuralUpdate
)


def resolve_category_name(category: Category | None, locale: str) -> str | None:
    if category is None:
        return None

    translations = category.translations
    if not translations:
        return None

    exact = next((t.name for t in translations if t.locale == locale), None)
    if exact:
        return exact

    lang = locale.split("-")[0]
    prefix_match = next((t.name for t in translations if t.locale.split("-")[0] == lang), None)
    if prefix_match:
        return prefix_match

    return translations[0].name


def to_posting_read(posting: RecurringPosting, current: RecurringTransactionRevision,
                    locale: str) -> RecurringPostingRead:
    return RecurringPostingRead(
        account_public_id=posting.account.public_id if posting.account else None,
        category_public_id=posting.category.public_id if posting.category else None,
        category_name=resolve_category_name(posting.category, locale),
        attributed_to_public_id=posting.attributed_to.public_id if posting.attributed_to else None,
        amount=posting.sign * current.amount,
        icon=posting.category.icon if posting.category else None,
    )


def to_recurring_read(recurring: RecurringTransaction, locale: str) -> RecurringTransactionRead:
    first = initial_revision(recurring.revisions)
    current = revision_at(recurring.revisions, recurring.next_run_on)

    return RecurringTransactionRead(
        public_id=recurring.public_id,
        kind=recurring.kind,
        currency=recurring.currency,
        label=recurring.label,
        description=recurring.description,
        interval_unit=recurring.interval_unit,
        interval_count=recurring.interval_count,
        anchor_to_month_end=recurring.anchor_to_month_end,
        start_date=first.effective_from,
        end_date=recurring.end_date,
        max_occurrences=recurring.max_occurrences,
        occurrences_generated=recurring.occurrences_generated,
        next_run_on=recurring.next_run_on,
        last_generated_on=recurring.last_generated_on,
        is_active=recurring.is_active,
        postings=[to_posting_read(p, current, locale) for p in recurring.postings],
    )


def _instantiate_transaction(recurring: RecurringTransaction, booked_on: date) -> Transaction:
    value = revision_at(recurring.revisions, booked_on)

    return Transaction(
        created_by_id=recurring.created_by_id,
        kind=recurring.kind,
        currency=recurring.currency,
        label=recurring.label,
        description=recurring.description,
        booked_on=booked_on,
        recurring_transaction_id=recurring.id,
        postings=[
            Posting(
                account_id=rp.account_id,
                category_id=rp.category_id,
                attributed_to_id=rp.attributed_to_id,
                amount=rp.sign * value.amount,
                currency=recurring.currency,
            )
            for rp in recurring.postings
        ],
    )


def _apply_structural_fields(
        recurring: RecurringTransaction,
        payload: RecurringDefinition,
) -> None:
    recurring.kind = payload.kind
    recurring.label = payload.label
    recurring.description = payload.description
    recurring.interval_unit = payload.interval_unit
    recurring.interval_count = payload.interval_count
    recurring.anchor_to_month_end = payload.anchor_to_month_end
    recurring.end_date = payload.end_date
    recurring.max_occurrences = payload.max_occurrences


def _build_postings(
        db: Session,
        user_id: int,
        payload: RecurringDefinition,
) -> list[RecurringPosting]:
    if payload.kind == TransactionKind.TRANSFER:
        from_account = _resolve_account(db, user_id, payload.from_account_public_id)
        to_account = _resolve_account(db, user_id, payload.to_account_public_id)
        source_sign, destination_sign = TRANSFER_SIGNS
        return [
            RecurringPosting(account_id=from_account.id, sign=source_sign),
            RecurringPosting(account_id=to_account.id, sign=destination_sign),
        ]

    category = _resolve_category(db, user_id, payload.category_public_id, payload.kind)
    account = _resolve_account(db, user_id, payload.account_public_id)
    account_sign, category_sign = posting_signs(payload.kind)

    return [
        RecurringPosting(category_id=category.id, sign=category_sign),
        RecurringPosting(account_id=account.id, sign=account_sign),
    ]


def build_recurring_transaction(
        db: Session,
        user_id: int,
        payload: RecurringEntryWrite | RecurringTransferWrite,
) -> RecurringTransaction:
    recurring = RecurringTransaction(
        created_by_id=user_id,
        currency=payload.currency,
        occurrences_generated=0,
        next_run_on=payload.start_date,
        last_generated_on=None,
        is_active=True,
    )
    _apply_structural_fields(recurring, payload)
    recurring.postings = _build_postings(db, user_id, payload)
    return recurring


def sync_schedule(
        db: Session,
        recurring: RecurringTransaction,
        *,
        today: date,
        generate_backfill: bool,
) -> None:
    """
    Recompute next_run_on / is_active from the origin (first revision), and
    backfill the occurrences due up to `today` if requested. To call after any
    mutation touching the revisions or the scheduling fields.
    """
    origin_date = initial_revision(recurring.revisions).effective_from
    ensure_end_date_not_before_start(origin_date, recurring.end_date)

    due, next_run = due_occurrences(
        origin_date, recurring.interval_unit, recurring.interval_count,
        recurring.anchor_to_month_end, today, recurring.max_occurrences, recurring.end_date,
    )

    if generate_backfill and due:
        already_booked = set(db.scalars(
            select(Transaction.booked_on).where(Transaction.recurring_transaction_id == recurring.id)
        ))
        new_occurrences = [d for d in due if d not in already_booked]
        if new_occurrences:
            for booked_on in new_occurrences:
                db.add(_instantiate_transaction(recurring, booked_on))
            recurring.occurrences_generated += len(new_occurrences)
            recurring.last_generated_on = new_occurrences[-1]

    recurring.next_run_on = next_run
    recurring.is_active = True
    if recurring.max_occurrences is not None and recurring.occurrences_generated >= recurring.max_occurrences:
        recurring.is_active = False
    if recurring.end_date is not None and next_run > recurring.end_date:
        recurring.is_active = False


def _resolve_recurring(db: Session, user_id: int, public_id: UUID) -> RecurringTransaction:
    stmt = (
        select(RecurringTransaction)
        .where(
            RecurringTransaction.public_id == public_id,
            visible_to_user(user_id)
        )
    )

    recurring = db.scalar(stmt)

    if recurring is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recurring transaction not found")

    return recurring


def delete_transactions_for_recurring(db: Session, recurring: RecurringTransaction):
    db.execute(
        delete(Transaction)
        .where(Transaction.recurring_transaction_id == recurring.id)
    )
