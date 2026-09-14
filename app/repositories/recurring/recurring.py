from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.category import Category
from app.models.recurring import RecurringPosting, RecurringTransaction
from app.models.transaction import TransactionKind
from app.repositories.recurring.queries import build_filters
from app.repositories.recurring.resolvers import to_recurring_read
from app.schemas.recurring import RecurringTransactionListResponse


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
