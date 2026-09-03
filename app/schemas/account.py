from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

# ISO 4217. Stored per account so an amount is never ambiguous -- not to provide
# multi-currency: that also needs an exchange rate frozen at booking time. Until
# then a transaction must keep all its accounts in one currency.
Currency = Field(default="EUR", min_length=3, max_length=3)


class AccountCreate(BaseModel):
    model_config = {"extra": "forbid"}

    label: str = Field(min_length=1, max_length=120)
    currency: str = Currency

    # Optional, and signed on purpose: a credit card or an overdraft starts
    # negative, so no gt=0 here unlike a transaction amount.
    initial_balance: Decimal = Field(default=Decimal("0"), max_digits=12, decimal_places=2)

    @field_validator("currency")
    @classmethod
    def _upper(cls, value: str) -> str:
        """Normalised on the way in so "eur" and "EUR" cannot coexist as two
        currencies on two accounts of the same user."""
        if not value.isalpha():
            raise ValueError("currency must be a 3-letter ISO 4217 code")
        return value.upper()


class AccountItemOut(BaseModel):
    """Nested form, used inside TransactionOut. Mirrors CategoryItemOut."""

    model_config = ConfigDict(from_attributes=True)

    public_id: UUID
    label: str
    currency: str


class AccountOut(AccountItemOut):
    initial_balance: Decimal

    # initial_balance + the sum of the account's postings. Computed, never stored:
    # a stored balance is one more thing that can drift from the postings that
    # justify it. A cache belongs here only once this is measurably slow.
    balance: Decimal

    created_at: datetime
