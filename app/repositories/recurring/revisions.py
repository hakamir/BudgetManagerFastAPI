from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session
from starlette import status

from app.models.recurring import RecurringTransaction, RecurringTransactionRevision
from app.schemas.recurring import RecurringEntryWrite, RecurringTransferWrite


def list_revisions(recurring: RecurringTransaction) -> list[RecurringTransactionRevision]:
    return sorted(recurring.revisions, key=lambda r: r.effective_from)


def current_revision(recurring: RecurringTransaction, next_run_on: date) -> RecurringTransactionRevision:
    revisions = list_revisions(recurring)

    applicable = [r for r in revisions if r.effective_from <= next_run_on]
    if not applicable:
        return first_revision(recurring)

    return applicable[-1]


def first_revision(recurring: RecurringTransaction, ) -> RecurringTransactionRevision:
    return list_revisions(recurring)[0]


def resolve_value_for_date(
        revisions_sorted: list[RecurringTransactionRevision],
        booked_on: date,
) -> RecurringTransactionRevision:
    """revisions_sorted must be filtered by ascending effective_from.
    Return the last revision where effective_from <= booked_on."""
    applicable = revisions_sorted[0]
    for revision in revisions_sorted:
        if revision.effective_from > booked_on:
            break
        applicable = revision
    return applicable


def seed_initial_revision(
        user_id: int,
        recurring: RecurringTransaction,
        payload: RecurringEntryWrite | RecurringTransferWrite,
) -> RecurringTransactionRevision:
    """Called just after a flush of create_recurring (recurring.id required)."""
    revision = RecurringTransactionRevision(
        effective_from=payload.start_date,
        amount=payload.amount,
        created_by_id=user_id,
    )
    recurring.revisions.append(revision)
    return revision


def correct_revision(
        recurring: RecurringTransaction,
        revision_id: UUID,
        *,
        effective_from: date,
        amount: Decimal,
) -> RecurringTransactionRevision:
    revision = next((r for r in recurring.revisions if r.public_id == revision_id), None)

    if revision is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Revision not found")

    conflicting = next(
        (r for r in recurring.revisions if r.id != revision.id and r.effective_from == effective_from), None)

    if conflicting is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A revision already exists for this effective date")

    revision.effective_from = effective_from
    revision.amount = amount

    return revision


def add_revision(
        db: Session,
        user_id: int,
        recurring: RecurringTransaction,
        *,
        effective_from: date,
        amount: Decimal,
) -> RecurringTransactionRevision:
    existing = next((r for r in recurring.revisions if r.effective_from == effective_from), None)
    if existing:
        existing.amount = amount
        return existing

    revision = RecurringTransactionRevision(
        recurring_transaction_id=recurring.id,
        effective_from=effective_from,
        amount=amount,
        created_by_id=user_id,
    )
    db.add(revision)
    db.flush()
    recurring.revisions.append(revision)
    return revision


def delete_revision(recurring: RecurringTransaction, revision_id: UUID) -> None:
    if len(recurring.revisions) <= 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cannot delete the only remaining revision")

    revision = next((r for r in recurring.revisions if r.public_id == revision_id), None)
    if revision is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Revision not found")

    recurring.revisions.remove(revision)