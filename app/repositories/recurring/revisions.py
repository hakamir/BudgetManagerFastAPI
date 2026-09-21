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


def current_revision(recurring: RecurringTransaction) -> RecurringTransactionRevision:
    return list_revisions(recurring)[-1]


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
        currency=payload.currency,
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
        currency: str,
) -> RecurringTransactionRevision:
    revision = next((r for r in recurring.revisions if r.public_id == revision_id), None)

    if revision is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Revision not found", )

    conflicting_revision = next(
        (r for r in recurring.revisions if r.id != revision.id and r.effective_from == effective_from), None)

    if conflicting_revision is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A revision already exists for this effective date",)

    revision.effective_from = effective_from
    revision.amount = amount
    revision.currency = currency

    return revision


def add_revision(
        db: Session,
        user_id: int,
        recurring: RecurringTransaction,
        *,
        effective_from: date,
        amount: Decimal,
        currency: str,
) -> RecurringTransactionRevision:
    """Deux appels le même jour = correction implicite (cohérent avec la
    contrainte unique (recurring_transaction_id, effective_from))."""
    existing = next((r for r in recurring.revisions if r.effective_from == effective_from), None)
    if existing:
        existing.amount, existing.currency = amount, currency
        revision = existing
    else:
        revision = RecurringTransactionRevision(
            recurring_transaction_id=recurring.id,
            effective_from=effective_from,
            amount=amount, currency=currency,
            created_by_id=user_id,
        )
        db.add(revision)
        db.flush()
        recurring.revisions.append(revision)

    return revision
