from datetime import date
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from starlette import status

from app.models.category import Category
from app.schemas.recurring import RecurringPostingRead, RecurringTransactionRead
from app.repositories.common import _resolve_account, _resolve_category, _signed_amounts
from app.models.recurring import RecurringPosting, RecurringTransaction, RecurringTransactionRevision
from app.models.transaction import TransactionKind, Transaction, Posting
from app.schemas.recurring import RecurringEntryWrite, RecurringTransferWrite
from app.repositories.recurring.queries import visible_to_user
from app.repositories.recurring.revisions import resolve_value_for_date, current_revision, first_revision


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


def to_posting_read(posting: RecurringPosting, locale: str) -> RecurringPostingRead:
    return RecurringPostingRead(
        account_public_id=posting.account.public_id if posting.account else None,
        category_public_id=posting.category.public_id if posting.category else None,
        category_name=resolve_category_name(posting.category, locale),
        attributed_to_public_id=posting.attributed_to.public_id if posting.attributed_to else None,
        amount=posting.amount,
        currency=posting.currency,
        icon=posting.category.icon if posting.category else None,
    )


def to_recurring_read(recurring: RecurringTransaction, locale: str) -> RecurringTransactionRead:
    first = first_revision(recurring)
    current = current_revision(recurring)

    return RecurringTransactionRead(
        public_id=recurring.public_id,
        kind=recurring.kind,
        currency=current.currency,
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
        postings=[to_posting_read(p, locale) for p in recurring.postings],
    )


def _instantiate_transaction(
        recurring: RecurringTransaction,
        booked_on: date,
        revisions_sorted: list[RecurringTransactionRevision],
) -> Transaction:
    value = resolve_value_for_date(revisions_sorted, booked_on)

    return Transaction(
        created_by_id=recurring.created_by_id,
        kind=recurring.kind,
        currency=value.currency,
        label=recurring.label,
        description=recurring.description,
        booked_on=booked_on,
        recurring_transaction_id=recurring.id,
        postings=[
            Posting(
                account_id=rp.account_id,
                category_id=rp.category_id,
                attributed_to_id=rp.attributed_to_id,
                # The sign (account debited/credited, from/to) is structured and
                # never changes; only the magnitude varies depending on the revision.
                amount=(1 if rp.amount >= 0 else -1) * value.amount,
                currency=value.currency,
            )
            for rp in recurring.postings
        ],
    )


def _apply_structural_fields(
        recurring: RecurringTransaction,
        payload: RecurringEntryWrite | RecurringTransferWrite,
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
        payload: RecurringEntryWrite | RecurringTransferWrite,
) -> list[RecurringPosting]:
    if payload.kind == TransactionKind.TRANSFER:
        from_account = _resolve_account(db, user_id, payload.from_account_public_id)
        to_account = _resolve_account(db, user_id, payload.to_account_public_id)

        return [
            RecurringPosting(account_id=from_account.id, amount=-payload.amount, currency=payload.currency),
            RecurringPosting(account_id=to_account.id, amount=payload.amount, currency=payload.currency),
        ]

    category = _resolve_category(db, user_id, payload.category_public_id, payload.kind)
    account = _resolve_account(db, user_id, payload.account_public_id)
    account_amount, category_amount = _signed_amounts(payload.kind, payload.amount)

    return [
        RecurringPosting(category_id=category.id, amount=category_amount, currency=payload.currency),
        RecurringPosting(account_id=account.id, amount=account_amount, currency=payload.currency),
    ]


def build_recurring_transaction(
        db: Session,
        user_id: int,
        payload: RecurringEntryWrite | RecurringTransferWrite,
) -> RecurringTransaction:
    recurring = RecurringTransaction(
        created_by_id=user_id,
        occurrences_generated=0,
        next_run_on=payload.start_date,
        last_generated_on=None,
        is_active=True,
    )
    _apply_structural_fields(recurring, payload)
    recurring.postings = _build_postings(db, user_id, payload)
    return recurring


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
