from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, StringConstraints

from app.models import SharingMemberStatus, SharingPeriodStatus, SharingPeriodUnit, SharingSplitMode, \
    SharingTermsStatus, SharingZeroIncomePolicy


class SharingMemberOut(BaseModel):
    user_public_id: UUID
    first_name: str | None  # None if anonymized or no profile
    last_name: str | None
    avatar_url: str | None
    status: SharingMemberStatus
    joined_at: datetime | None  # None while invited
    left_at: datetime | None
    is_me: bool


class SharingBalanceOut(BaseModel):
    user_public_id: UUID
    paid_amount: Decimal
    due_amount: Decimal
    carried_in_amount: Decimal
    settled_amount: Decimal
    net_amount: Decimal  # paid - due + carried_in


class SharingPeriodOut(BaseModel):
    public_id: UUID
    status: SharingPeriodStatus
    starts_on: date
    ends_on: date
    closed_at: datetime | None
    settled_at: datetime | None
    balances: list[SharingBalanceOut]  # snapshot if closed, computed live if open
    prorata_unavailable: bool  # income_prorata rules without any income: balances show an equal split
    merged_count: int # Periods folded into this one (1 = None)


class SharingTermsShareOut(BaseModel):
    user_public_id: UUID
    weight: Decimal | None


class SharingTermsVoteOut(BaseModel):
    user_public_id: UUID
    approved: bool
    voted_at: datetime


class SharingTermsOut(BaseModel):
    public_id: UUID
    status: SharingTermsStatus
    split_mode: SharingSplitMode
    period_unit: SharingPeriodUnit
    period_count: int
    zero_income_policy: SharingZeroIncomePolicy
    effective_from: date
    proposed_by_public_id: UUID
    created_at: datetime
    decided_at: datetime | None
    shares: list[SharingTermsShareOut]
    votes: list[SharingTermsVoteOut]


class SharingGroupOut(BaseModel):
    public_id: UUID
    name: str
    currency: str
    created_by_public_id: UUID | None  # created_by_id is SET NULL
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    members: list[SharingMemberOut]
    current_terms: SharingTermsOut | None
    pending_terms: SharingTermsOut | None
    upcoming_terms: SharingTermsOut | None
    current_period: SharingPeriodOut | None
    open_periods: list[SharingPeriodOut] # Unclosed periods, oldest first: merged, current, future
    merge_planned_on: date | None # the day the next merge happens, if one is comint


class SharingPeriodsWrite(BaseModel):
    model_config = {"extra": "forbid"}

    count: int = Field(ge=1)


class SharingPeriodSyncOut(BaseModel):
    created: int
    merged: int  # periods absorbed into the oldest unclosed one


class SharingGroupWrite(BaseModel):
    model_config = {"extra": "forbid"}

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    currency: str = Field(min_length=3, max_length=3)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Name cannot be empty")

        return value

    @field_validator("currency")
    @classmethod
    def _upper(cls, value: str) -> str:
        if not value.isalpha():
            raise ValueError("Currency must be a 3-letter ISO 4217 code")
        return value.upper()


class SharingInviteWrite(BaseModel):
    model_config = {"extra": "forbid"}

    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=3, max_length=120)]


class SharingInvitationWrite(BaseModel):
    model_config = {"extra": "forbid"}

    response: Literal["accept", "decline"]


class SharingInvitationOut(BaseModel):
    model_config = {"extra": "forbid"}

    status: SharingMemberStatus
    joined_at: datetime | None
    left_at: datetime | None


class SharingTermsShareWrite(BaseModel):
    """A share dictated by the client: manual split only."""
    model_config = {"extra": "forbid"}

    user_public_id: UUID
    weight: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)


class SharingTermsWrite(BaseModel):
    model_config = {"extra": "forbid"}

    # Rules apply from this period on (the current or a future one), or to this period alone (a past one).
    # The cadence of the periods is not part of the rules: it keeps the one of the target.
    target_period_public_id: UUID
    split_mode: SharingSplitMode
    zero_income_policy: SharingZeroIncomePolicy | None = None  # income_prorata only, default: reimburse
    shares: list[SharingTermsShareWrite] = Field(default_factory=list)


class SharingTermsVoteWrite(BaseModel):
    model_config = {"extra": "forbid"}

    approved: bool


class SharingIncomeAllocationWrite(BaseModel):
    model_config = {"extra": "forbid"}

    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class SharingIncomeAllocationOut(BaseModel):
    transaction_public_id: UUID
    label: str
    booked_on: date
    income_amount: Decimal
    amount: Decimal
    created_at: datetime


class SharingTransactionsWrite(BaseModel):
    model_config = {"extra": "forbid"}

    transaction_public_ids: list[UUID] = Field(min_length=1, max_length=100)

    @field_validator("transaction_public_ids")
    @classmethod
    def _deduplicate(cls, value: list[UUID]) -> list[UUID]:
        return list(dict.fromkeys(value))


class SharingTransactionsChangedOut(BaseModel):
    transaction_public_ids: list[UUID]  # the transactions whose link actually changed
