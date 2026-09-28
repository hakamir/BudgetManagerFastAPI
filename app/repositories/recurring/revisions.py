from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.domain.errors import NotFoundError
from app.domain.revisions import ensure_effective_date_available, ensure_revision_can_be_deleted
from app.models.recurring import RecurringTransaction, RecurringTransactionRevision
from app.schemas.recurring import RecurringEntryWrite, RecurringTransferWrite


def get_revision(recurring: RecurringTransaction, revision_public_id: UUID) -> RecurringTransactionRevision:
    revision = next((r for r in recurring.revisions if r.public_id == revision_public_id), None)

    if revision is None:
        raise NotFoundError("Revision not found")

    return revision


def seed_initial_revision(
        user_id: int,
        recurring: RecurringTransaction,
        payload: RecurringEntryWrite | RecurringTransferWrite,
) -> RecurringTransactionRevision:
    """Appended through the relationship: the foreign key is set when the recurring transaction is flushed."""
    revision = RecurringTransactionRevision(
        effective_from=payload.start_date,
        amount=payload.amount,
        created_by_id=user_id,
    )
    recurring.revisions.append(revision)
    return revision


def correct_revision(
        recurring: RecurringTransaction,
        revision_public_id: UUID,
        *,
        effective_from: date,
        amount: Decimal,
) -> RecurringTransactionRevision:
    revision = get_revision(recurring, revision_public_id)
    ensure_effective_date_available(recurring.revisions, effective_from, ignore=revision)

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
    """Upsert: a revision on an already revised date replaces its amount."""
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


def delete_revision(recurring: RecurringTransaction, revision_public_id: UUID) -> None:
    ensure_revision_can_be_deleted(recurring.revisions)
    recurring.revisions.remove(get_revision(recurring, revision_public_id))
