from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.category import CategoryType
from app.schemas.category import CategoryItemOut

# Mirrors Numeric(12, 2) and the ck_transaction_amount_positive check, so a bad
# amount is rejected with a 422 instead of reaching Postgres -- and so 12.345 is
# refused outright rather than silently rounded to 12.35 on insert.
Amount = Field(gt=0, max_digits=12, decimal_places=2)


class TransactionCreate(BaseModel):
    model_config = {"extra": "forbid"}

    category_public_id: UUID
    amount: Decimal = Amount
    label: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=255)
    booked_on: date


class TransactionUpdate(BaseModel):
    """
    Partial update. Only the fields present in the request body are applied,
    which is what lets `description: null` clear the note while an omitted
    `description` leaves it untouched.
    """
    model_config = {"extra": "forbid"}

    category_public_id: UUID | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    label: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=255)
    booked_on: date | None = None


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_id: UUID

    # Always positive, as stored. `direction` carries the expense/income sense,
    # so the client renders -amount for an expense.
    amount: Decimal
    direction: CategoryType
    currency: str

    label: str
    description: str | None
    booked_on: date

    # None only if the category has no translation in the requested locale nor
    # in the English fallback.
    category: CategoryItemOut | None

    created_at: datetime
    updated_at: datetime
