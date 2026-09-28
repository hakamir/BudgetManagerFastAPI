from datetime import date
from decimal import Decimal
from typing import Literal, Annotated, Union
from uuid import UUID

from pydantic import BaseModel, model_validator, Field

from app.models.recurring import RecurrenceUnit
from app.models.transaction import TransactionKind
from app.schemas.transaction import Amount
from app.schemas.icon import IconOut


class RecurringTransactionRevisionRead(BaseModel):
    public_id: UUID
    effective_from: date
    amount: Decimal
    # currency supprimée d'ici, disponible via la recurring parente


class RecurringRevisionCreate(BaseModel):
    model_config = {"extra": "forbid"}
    amount: Decimal = Amount
    effective_from: date
    generate_previous_transactions: bool = False


class RecurringRevisionCorrect(BaseModel):
    model_config = {"extra": "forbid"}
    amount: Decimal = Amount
    effective_from: date


class RecurringPostingRead(BaseModel):
    account_public_id: UUID | None
    category_public_id: UUID | None
    category_name: str | None
    attributed_to_public_id: UUID | None
    amount: Decimal  # sign * amount of the revision in force at the next run
    icon: IconOut | None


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


class _RecurringCreateBase(BaseModel):
    model_config = {"extra": "forbid"}

    amount: Decimal = Amount
    label: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=255)
    currency: str

    interval_unit: RecurrenceUnit
    interval_count: int = Field(default=1, gt=0)
    anchor_to_month_end: bool = False

    start_date: date
    end_date: date | None = None
    max_occurrences: int | None = None

    generate_previous_transactions: bool = False

    @model_validator(mode="after")
    def _check_dates(self):
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class _RecurringUpdateBase(BaseModel):
    model_config = {"extra": "forbid"}

    amount: Decimal = Amount
    label: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=255)
    currency: str

    interval_unit: RecurrenceUnit
    interval_count: int = Field(default=1, gt=0)
    anchor_to_month_end: bool = False

    end_date: date | None = None
    max_occurrences: int | None = None

    new_revision: bool = False
    revision_effective_from: date | None = None

    generate_previous_transactions: bool = False

    @model_validator(mode="after")
    def _check_revision_effective_from(self):
        if self.new_revision and self.revision_effective_from is None:
            raise ValueError("revision_effective_from is required when new_revision is true")
        return self


class RecurringEntryWrite(_RecurringCreateBase):
    kind: Literal[TransactionKind.EXPENSE, TransactionKind.INCOME]
    account_public_id: UUID
    category_public_id: UUID


class RecurringTransferWrite(_RecurringCreateBase):
    kind: Literal[TransactionKind.TRANSFER]
    from_account_public_id: UUID
    to_account_public_id: UUID

    @model_validator(mode="after")
    def _distinct_accounts(self):
        if self.from_account_public_id == self.to_account_public_id:
            raise ValueError("from_account_public_id and to_account_public_id must differ")
        return self


RecurringTransactionCreate = Annotated[
    Union[RecurringEntryWrite, RecurringTransferWrite], Field(discriminator="kind")
]


# --- Structural Update ---

class _RecurringStructuralBase(BaseModel):
    model_config = {"extra": "forbid"}
    label: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=255)
    interval_unit: RecurrenceUnit
    interval_count: int = Field(default=1, gt=0)
    anchor_to_month_end: bool = False
    end_date: date | None = None
    max_occurrences: int | None = None
    generate_previous_transactions: bool = False


class RecurringEntryStructuralUpdate(_RecurringStructuralBase):
    kind: Literal[TransactionKind.EXPENSE, TransactionKind.INCOME]
    account_public_id: UUID
    category_public_id: UUID


class RecurringTransferStructuralUpdate(_RecurringStructuralBase):
    kind: Literal[TransactionKind.TRANSFER]
    from_account_public_id: UUID
    to_account_public_id: UUID

    @model_validator(mode="after")
    def _distinct_accounts(self):
        if self.from_account_public_id == self.to_account_public_id:
            raise ValueError("from_account_public_id and to_account_public_id must differ")
        return self


RecurringTransactionStructuralUpdate = Annotated[
    Union[RecurringEntryStructuralUpdate, RecurringTransferStructuralUpdate], Field(discriminator="kind")
]
