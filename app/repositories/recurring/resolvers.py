from datetime import date
from uuid import UUID

from sqlalchemy import select, delete
from sqlalchemy.orm import Session

from app.schemas.recurring import (
    RecurringEntryStructuralUpdate,
    RecurringEntryWrite,
    RecurringTransferStructuralUpdate,
    RecurringTransferWrite,
)
from app.domain.errors import NotFoundError
from app.domain.ledger import TRANSFER_SIGNS, ensure_kind_matches_group_type, posting_signs
from app.repositories.accounts import get_accessible_account
from app.repositories.category.category import get_accessible_category
from app.models.recurring import RecurringPosting, RecurringTransaction
from app.models.transaction import TransactionKind, Transaction, Posting
from app.domain.recurrence import due_occurrences, ensure_end_date_not_before_start
from app.domain.revisions import initial_revision, revision_at
from app.repositories.access import can_access_recurring

# Creation and structural update payloads both carry the full recurring definition.
type RecurringDefinition = (
        RecurringEntryWrite | RecurringTransferWrite | RecurringEntryStructuralUpdate | RecurringTransferStructuralUpdate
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
        from_account = get_accessible_account(db, user_id, payload.from_account_public_id)
        to_account = get_accessible_account(db, user_id, payload.to_account_public_id)
        source_sign, destination_sign = TRANSFER_SIGNS
        return [
            RecurringPosting(account_id=from_account.id, sign=source_sign),
            RecurringPosting(account_id=to_account.id, sign=destination_sign),
        ]

    category = get_accessible_category(db, user_id, payload.category_public_id)
    ensure_kind_matches_group_type(payload.kind, category.group.type)
    account = get_accessible_account(db, user_id, payload.account_public_id)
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


def get_accessible_recurring(db: Session, user_id: int, public_id: UUID) -> RecurringTransaction:
    stmt = (
        select(RecurringTransaction)
        .where(
            RecurringTransaction.public_id == public_id,
            can_access_recurring(user_id)
        )
    )

    recurring = db.scalar(stmt)

    if recurring is None:
        raise NotFoundError("Recurring transaction not found")

    return recurring


def delete_transactions_for_recurring(db: Session, recurring: RecurringTransaction):
    db.execute(
        delete(Transaction)
        .where(Transaction.recurring_transaction_id == recurring.id)
    )
