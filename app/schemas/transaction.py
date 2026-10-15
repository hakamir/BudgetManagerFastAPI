from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Union
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.transaction import TransactionKind
from app.schemas.account import AccountItemOut
from app.schemas.category import CategoryItemOut

# Stricter than the database on purpose: postings are Numeric(18, 4), but a
# currency amount typed by a user has no fractional cents, and 12.345 should be
# refused outright rather than silently rounded to 12.35 on insert. The extra
# scale in the column is headroom, not something the API should accept.
#
# Always positive: the sign is a consequence of `kind`, applied when the postings
# are built. The client never sends a signed amount.
Amount = Field(gt=0, max_digits=12, decimal_places=2)


class _TransactionWriteBase(BaseModel):
    model_config = {"extra": "forbid"}

    amount: Decimal = Amount
    label: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=255)
    booked_on: date


class TransactionEntryWrite(_TransactionWriteBase):
    """An expense or an income: one account, one category.

    `kind` is sent explicitly rather than derived from the category's group, so
    the request states its intent and a mismatch (an "income" on an expense
    category) is rejected instead of silently reinterpreted.
    """

    kind: Literal[TransactionKind.EXPENSE, TransactionKind.INCOME]
    currency: str
    account_public_id: UUID
    category_public_id: UUID
    sharing_group_public_id: UUID | None = None

    @model_validator(mode="after")
    def _only_expenses_are_shared(self):
        if self.sharing_group_public_id is not None and self.kind is not TransactionKind.EXPENSE:
            raise ValueError("Only an expense can belong to a sharing group")
        return self


class TransactionTransferWrite(_TransactionWriteBase):
    """A move between two of the user's own accounts: no category.

    A transfer is not income or expense -- the net effect on the user's wealth is
    zero -- which is why it carries no category and no sign.
    """

    kind: Literal[TransactionKind.TRANSFER]
    currency: str
    from_account_public_id: UUID
    to_account_public_id: UUID

    @model_validator(mode="after")
    def _distinct_accounts(self):
        if self.from_account_public_id == self.to_account_public_id:
            raise ValueError("from_account_public_id and to_account_public_id must differ")
        return self


# Discriminated on `kind`, so a transfer cannot carry a category and an expense
# cannot carry a destination account: the shape is validated, not just the values.
TransactionCreate = Annotated[
    Union[TransactionEntryWrite, TransactionTransferWrite],
    Field(discriminator="kind"),
]

# Full replacement, not a partial patch. Changing an amount, a category or an
# account now means rewriting the transaction's postings, and a partial payload
# cannot say what the resulting set of postings should be -- particularly across
# a kind change, where the fields themselves differ. PUT already means replace.
TransactionReplace = TransactionCreate


class RecurringTransactionSummary(BaseModel):
    public_id: UUID
    label: str


class IncomeAllocationSummary(BaseModel):
    group_public_id: UUID
    amount: Decimal


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    public_id: UUID

    # Replaces the old `direction`, which could only say expense or income and
    # was derived from the category's group. `kind` is stored on the transaction
    # and is the single source for the sense of the amount.
    kind: TransactionKind

    # Always positive, as sent. The client renders the sign from `kind`: an
    # expense negative, an income positive, a transfer neutral -- money moved
    # between the user's own accounts nets to zero.
    amount: Decimal
    currency: str

    label: str
    description: str | None
    booked_on: date

    # None for a transfer, which has no category.
    # Otherwise None only if the category has no translation in the requested
    # locale nor in the English fallback.
    category: CategoryItemOut | None

    # The account the transaction is booked on: debited for an expense, credited
    # for an income, the source for a transfer.
    account: AccountItemOut | None

    # Transfers only: the destination account. None for an expense or an income.
    counterparty_account: AccountItemOut | None

    recurring_transaction: RecurringTransactionSummary | None = None

    sharing_group_public_id: UUID | None = None
    # Transfers only: the sharing settlement this transfer records. Such a transfer cannot be changed.
    sharing_settlement_public_id: UUID | None = None
    paid_by_user_public_id: UUID | None = None
    # Incomes only: the part of this income counted in the income_prorata split of each group.
    sharing_income_allocations: list[IncomeAllocationSummary] = Field(default_factory=list)

    created_at: datetime
    updated_at: datetime
