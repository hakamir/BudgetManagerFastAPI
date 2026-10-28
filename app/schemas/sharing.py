from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, StringConstraints

from app.models import SharingMemberStatus, SharingPeriodStatus, SharingSplitMode, \
    SharingTermsStatus, SharingZeroIncomePolicy, SharingClosureStatus, SharingRemainderPolicy, SharingSettlementStatus
from app.schemas.account import AccountItemOut


class SharingMemberOut(BaseModel):
    user_public_id: UUID
    first_name: str | None  # None if anonymized or no profile
    last_name: str | None
    avatar_url: str | None
    status: SharingMemberStatus
    joined_at: datetime | None  # None while invited
    left_at: datetime | None
    leaves_on: date | None  # while leaving: the last day of the month he leaves after
    is_me: bool


class SharingBalanceOut(BaseModel):
    user_public_id: UUID
    paid_amount: Decimal
    due_amount: Decimal
    carried_in_amount: Decimal
    settled_amount: Decimal
    net_amount: Decimal  # paid - due + carried_in
    carried_out_amount: Decimal  # closed periods: what moves to the period that follows (> 0: to receive)
    waived_amount: Decimal  # closed periods: what the members forgave


class SharingPeriodOut(BaseModel):
    public_id: UUID
    status: SharingPeriodStatus
    starts_on: date
    ends_on: date
    closed_at: datetime | None
    balances: list[SharingBalanceOut]  # snapshot if closed, computed live if open
    prorata_unavailable: bool  # income_prorata rules without any income: balances show an equal split
    closure_public_id: UUID | None  # the closure that claimed the period, in progress or completed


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
    zero_income_policy: SharingZeroIncomePolicy
    effective_from: date
    proposed_by_public_id: UUID
    created_at: datetime
    decided_at: datetime | None
    shares: list[SharingTermsShareOut]
    votes: list[SharingTermsVoteOut]


class SharingClosureConfirmationOut(BaseModel):
    user_public_id: UUID
    confirmed_at: datetime


class SharingClosureResidualOut(BaseModel):
    user_public_id: UUID
    amount: Decimal  # > 0: to receive. What is carried to the next period, or waived, once the closure completes


class SharingSuggestedTransferOut(BaseModel):
    from_user_public_id: UUID
    to_user_public_id: UUID
    amount: Decimal


class SharingTransferOut(BaseModel):
    public_id: UUID
    status: SharingSettlementStatus
    from_user_public_id: UUID
    to_user_public_id: UUID
    amount: Decimal  # free: rounding, a part of the debt, even more than what is owed
    suggested_amount: Decimal  # what the debtor owed to this member when he declared it
    transferred_on: date  # the date on the members' bank accounts
    from_account: AccountItemOut | None  # only the member who sent the transfer sees it
    to_account: AccountItemOut | None  # only the member who received it sees it, once he accepted
    transaction_public_id: UUID | None  # the transfer in the members' accounts, once accepted
    created_at: datetime
    confirmed_at: datetime | None


class SharingClosureOut(BaseModel):
    public_id: UUID
    status: SharingClosureStatus
    remainder_policy: SharingRemainderPolicy
    created_by_public_id: UUID
    created_at: datetime
    decided_at: datetime | None
    period_public_ids: list[UUID]  # oldest first; empty once cancelled
    confirmations: list[SharingClosureConfirmationOut]
    residuals: list[SharingClosureResidualOut]  # in progress: computed live; completed: read from the snapshot
    suggested_transfers: list[SharingSuggestedTransferOut]  # in progress only
    transfers: list[SharingTransferOut]  # declared by the debtors, cancelled ones included
    # In progress only: the members leaving with this closure whose residual a carry cannot let go. The closure
    # cannot complete until they settle it by transfers or the policy becomes waive.
    unsettled_departure_user_public_ids: list[UUID]


class SharingTransferWrite(BaseModel):
    """A transfer the debtor already made: its amount and date are the ones of his bank."""
    model_config = {"extra": "forbid"}

    to_user_public_id: UUID
    from_account_public_id: UUID
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    transferred_on: date


class SharingTransferAcceptWrite(BaseModel):
    model_config = {"extra": "forbid"}

    to_account_public_id: UUID  # the account of the receiving member that got the transfer


class SharingClosureWrite(BaseModel):
    model_config = {"extra": "forbid"}

    period_public_ids: list[UUID] = Field(min_length=1)
    remainder_policy: SharingRemainderPolicy = SharingRemainderPolicy.CARRY
    transfers: list[SharingTransferWrite] = Field(default_factory=list)  # the creator's own transfers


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
    current_period_public_id: UUID | None  # the period covering today, read in `periods`
    periods: list[SharingPeriodOut]  # Every period, oldest first, whatever its status
    closure: SharingClosureOut | None  # the closure in progress, if any


class SharingPeriodsWrite(BaseModel):
    model_config = {"extra": "forbid"}

    count: int = Field(ge=1)


class SharingPeriodSyncOut(BaseModel):
    created: int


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
    user_public_id: UUID  # the member whose income it is
    label: str
    booked_on: date
    income_amount: Decimal
    amount: Decimal
    created_at: datetime


class SharingIncomeAllocationsOut(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[SharingIncomeAllocationOut]


class SharingTransactionsWrite(BaseModel):
    model_config = {"extra": "forbid"}

    transaction_public_ids: list[UUID] = Field(min_length=1, max_length=100)

    @field_validator("transaction_public_ids")
    @classmethod
    def _deduplicate(cls, value: list[UUID]) -> list[UUID]:
        return list(dict.fromkeys(value))


class SharingLeaveWrite(BaseModel):
    """The creator names who take the group over; nobody else sends anything."""
    model_config = {"extra": "forbid"}

    successor_user_public_id: UUID | None = None


class SharingTransactionsChangedOut(BaseModel):
    transaction_public_ids: list[UUID]  # the transactions whose link actually changed
