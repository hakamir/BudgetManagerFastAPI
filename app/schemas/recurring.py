from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.models.recurring import RecurrenceUnit
from app.models.transaction import TransactionKind


class RecurringPostingRead(BaseModel):
    account_public_id: UUID | None
    category_public_id: UUID | None
    category_name: str | None
    attributed_to_public_id: UUID | None
    amount: Decimal
    currency: str


class RecurringTransactionRead(BaseModel):
    public_id: UUID
    kind: TransactionKind
    currency: str
    label: str
    description: str | None

    interval_unit: RecurrenceUnit
    interval_count: int
    anchor_to_month_end: bool

    start_date: date
    end_date: date | None
    max_occurrences: int | None
    occurrences_generated: int

    next_run_on: date
    last_generated_on: date | None
    is_active: bool

    postings: list[RecurringPostingRead]


class RecurringTransactionListResponse(BaseModel):
    items: list[RecurringTransactionRead]
    total: int
    limit: int
    offset: int