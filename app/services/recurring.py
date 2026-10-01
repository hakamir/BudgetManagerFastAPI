from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.domain.errors import NotFoundError
from app.domain.ledger import TRANSFER_SIGNS, ensure_kind_matches_group_type, posting_signs
from app.domain.revisions import ensure_effective_date_available, ensure_revision_can_be_deleted, sort_revisions

from app.models import RecurringPosting, RecurringTransaction, TransactionKind
from app.models.recurring import RecurringTransactionRevision

import app.repositories.recurring as recurring_repo
import app.repositories.accounts as accounts_repo
import app.repositories.categories as categories_repo

from app.schemas.recurring import (
    RecurringEntryStructuralUpdate,
    RecurringEntryWrite,
    RecurringRevisionCorrect,
    RecurringRevisionCreate,
    RecurringTransactionCreate,
    RecurringTransactionListResponse,
    RecurringTransactionRead,
    RecurringTransactionStructuralUpdate,
    RecurringTransferStructuralUpdate,
    RecurringTransferWrite,
)

from app.serializers.recurring import serialize_recurring

from app.services.scheduling import reschedule

# Creation and structural update payloads both carry the full recurring definition.
type RecurringDefinition = (
        RecurringEntryWrite | RecurringTransferWrite | RecurringEntryStructuralUpdate | RecurringTransferStructuralUpdate
)


# ---------------------------------------------------------------------------
# Definition
# ---------------------------------------------------------------------------


def _apply_definition(recurring: RecurringTransaction, payload: RecurringDefinition) -> None:
    recurring.kind = payload.kind
    recurring.label = payload.label
    recurring.description = payload.description
    recurring.interval_unit = payload.interval_unit
    recurring.interval_count = payload.interval_count
    recurring.anchor_to_month_end = payload.anchor_to_month_end
    recurring.end_date = payload.end_date
    recurring.max_occurrences = payload.max_occurrences


def _build_postings(db: Session, user_id: int, payload: RecurringDefinition) -> list[RecurringPosting]:
    """Signed templates of the future postings; the amount comes from the revision in force."""
    match payload:
        case RecurringTransferWrite() | RecurringTransferStructuralUpdate():
            source = accounts_repo.get_accessible_account(db, user_id, payload.from_account_public_id)
            destination = accounts_repo.get_accessible_account(db, user_id, payload.to_account_public_id)
            source_sign, destination_sign = TRANSFER_SIGNS
            return [
                RecurringPosting(account_id=source.id, sign=source_sign),
                RecurringPosting(account_id=destination.id, sign=destination_sign),
            ]
        case RecurringEntryWrite() | RecurringEntryStructuralUpdate():
            category = categories_repo.get_accessible_category(db, user_id, payload.category_public_id)
            ensure_kind_matches_group_type(payload.kind, category.group.type)
            account = accounts_repo.get_accessible_account(db, user_id, payload.account_public_id)
            account_sign, category_sign = posting_signs(payload.kind)
            return [
                RecurringPosting(category_id=category.id, sign=category_sign),
                RecurringPosting(account_id=account.id, sign=account_sign),
            ]
        case _:
            raise ValueError(f"Unsupported payload type: {type(payload)}")


# ---------------------------------------------------------------------------
# Revisions
# ---------------------------------------------------------------------------


def _get_revision(recurring: RecurringTransaction, revision_public_id: UUID) -> RecurringTransactionRevision:
    revision = next((r for r in recurring.revisions if r.public_id == revision_public_id), None)

    if revision is None:
        raise NotFoundError("Revision not found")

    return revision


def _upsert_revision(user_id: int, recurring: RecurringTransaction, effective_from: date, amount: Decimal) -> None:
    """A revision on an already revised date replaces its amount."""
    existing = next((r for r in recurring.revisions if r.effective_from == effective_from), None)

    if existing is not None:
        existing.amount = amount
        return

    recurring.revisions.append(
        RecurringTransactionRevision(effective_from=effective_from, amount=amount, created_by_id=user_id)
    )


# ---------------------------------------------------------------------------
# Use cases
# ---------------------------------------------------------------------------


def list_recurring(
        db: Session,
        user_id: int,
        locale: str,
        limit: int,
        offset: int,
        account: UUID | None = None,
        is_active: bool | None = None,
        kind: TransactionKind | None = None,
        category_group_public_ids: list[UUID] | None = None,
        next_run_from: date | None = None,
        next_run_to: date | None = None,
) -> RecurringTransactionListResponse:
    conditions = recurring_repo.recurring_list_filters(
        user_id, account, is_active, kind, category_group_public_ids, next_run_from, next_run_to,
    )
    total, items = recurring_repo.load_recurring_page(db, conditions, limit, offset)

    return RecurringTransactionListResponse(
        items=[serialize_recurring(recurring, locale) for recurring in items], total=total, limit=limit, offset=offset,
    )


def list_recurring_revisions(db: Session, user_id: int, public_id: UUID) -> list[RecurringTransactionRevision]:
    return sort_revisions(recurring_repo.get_accessible_recurring(db, user_id, public_id).revisions)


def _commit_and_serialize(db: Session, recurring: RecurringTransaction, locale: str) -> RecurringTransactionRead:
    db.commit()
    db.refresh(recurring)
    return serialize_recurring(recurring, locale)


def create_recurring(
        db: Session,
        user_id: int,
        payload: RecurringTransactionCreate,
        locale: str,
        *,
        today: date | None = None,
) -> RecurringTransactionRead:
    recurring = RecurringTransaction(
        created_by_id=user_id,
        currency=payload.currency,
        occurrences_generated=0,
        next_run_on=payload.start_date,
        last_generated_on=None,
        is_active=True,
        revisions=[
            RecurringTransactionRevision(effective_from=payload.start_date, amount=payload.amount, created_by_id=user_id)
        ],
    )
    _apply_definition(recurring, payload)
    recurring.postings = _build_postings(db, user_id, payload)
    db.add(recurring)
    # The backfill books transactions referencing recurring.id.
    db.flush()

    reschedule(db, recurring, today=today or date.today(), backfill=payload.generate_previous_transactions)
    return _commit_and_serialize(db, recurring, locale)


def update_recurring(
        db: Session,
        user_id: int,
        public_id: UUID,
        payload: RecurringTransactionStructuralUpdate,
        locale: str,
        *,
        today: date | None = None,
) -> RecurringTransactionRead:
    """Replaces the definition (schedule, label, accounts, category); amounts are revised separately."""
    recurring = recurring_repo.get_accessible_recurring(db, user_id, public_id, for_update=True)
    _apply_definition(recurring, payload)
    recurring.postings = _build_postings(db, user_id, payload)

    reschedule(db, recurring, today=today or date.today(), backfill=payload.generate_previous_transactions)
    return _commit_and_serialize(db, recurring, locale)


def create_recurring_revision(
        db: Session,
        user_id: int,
        public_id: UUID,
        payload: RecurringRevisionCreate,
        locale: str,
        *,
        today: date | None = None,
) -> RecurringTransactionRead:
    recurring = recurring_repo.get_accessible_recurring(db, user_id, public_id, for_update=True)
    _upsert_revision(user_id, recurring, payload.effective_from, payload.amount)

    reschedule(db, recurring, today=today or date.today(), backfill=payload.generate_previous_transactions)
    return _commit_and_serialize(db, recurring, locale)


def correct_recurring_revision(
        db: Session,
        user_id: int,
        public_id: UUID,
        revision_id: UUID,
        payload: RecurringRevisionCorrect,
        locale: str,
        *,
        today: date | None = None,
) -> RecurringTransactionRead:
    recurring = recurring_repo.get_accessible_recurring(db, user_id, public_id, for_update=True)
    revision = _get_revision(recurring, revision_id)
    ensure_effective_date_available(recurring.revisions, payload.effective_from, ignore=revision)
    revision.effective_from = payload.effective_from
    revision.amount = payload.amount

    reschedule(db, recurring, today=today or date.today(), backfill=False)
    return _commit_and_serialize(db, recurring, locale)


def delete_recurring_revision(
        db: Session,
        user_id: int,
        public_id: UUID,
        revision_id: UUID,
        locale: str,
        *,
        today: date | None = None,
) -> RecurringTransactionRead:
    recurring = recurring_repo.get_accessible_recurring(db, user_id, public_id, for_update=True)
    ensure_revision_can_be_deleted(recurring.revisions)
    recurring.revisions.remove(_get_revision(recurring, revision_id))
    db.flush()

    reschedule(db, recurring, today=today or date.today(), backfill=False)
    return _commit_and_serialize(db, recurring, locale)


def delete_recurring(db: Session, user_id: int, public_id: UUID, *, with_transactions: bool = False) -> None:
    """Generated transactions are kept by default: they are history, the rule is only their template."""
    recurring = recurring_repo.get_accessible_recurring(db, user_id, public_id, for_update=True)

    if with_transactions:
        recurring_repo.delete_generated_transactions(db, recurring)

    db.delete(recurring)
    db.commit()
