import enum
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, Enum as SqlEnum, ForeignKey,
    Index, Numeric, String, UUID, UniqueConstraint, func, text, ForeignKeyConstraint,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def _pg_enum(cls: type[enum.Enum], name: str) -> SqlEnum:
    return SqlEnum(cls, name=name, values_callable=lambda e: [x.value for x in e])


class SharingSplitMode(str, enum.Enum):
    EQUAL = "equal"
    INCOME_PRORATA = "income_prorata"
    MANUAL = "manual"


class SharingMemberStatus(str, enum.Enum):
    INVITED = "invited"
    ACTIVE = "active"
    LEFT = "left"


class SharingTermsStatus(str, enum.Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class SharingPeriodStatus(str, enum.Enum):
    OPEN = "open"
    CLOSED = "closed"  # balances frozen by a closure


class SharingSettlementStatus(str, enum.Enum):
    REQUESTED = "requested"  # the debtor declared the transfer, the creditor must choose the account that received it
    AWAITING_CONFIRMATION = "awaiting_confirmation"  # the transfer is recorded, the closure waits for its completion
    CONFIRMED = "confirmed"  # the closure is completed
    CANCELLED = "cancelled"


class SharingClosureStatus(str, enum.Enum):
    PENDING = "pending"  # waiting for the receiving accounts and the confirmations
    SUSPENDED = "suspended"  # a covered period changed: the confirmations were cleared, a member resumes it
    COMPLETED = "completed"  # the periods are closed and their balances frozen
    CANCELLED = "cancelled"


class SharingRemainderPolicy(str, enum.Enum):
    CARRY = "carry"  # what is still due after the transfers moves to the period that follows the closed ones
    WAIVE = "waive"  # what is still due is forgiven: nothing moves


class SharingZeroIncomePolicy(str, enum.Enum):
    REIMBURSE = "reimburse"  # a member without income owes nothing, the others reimburse what they paid
    EXCLUDE = "exclude"  # what a member without income paid is not counted in the split


class SharingGroup(Base):
    __tablename__ = "sharing_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), server_default="EUR", nullable=False)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now(), nullable=False)

    members: Mapped[list["SharingGroupMember"]] = relationship(back_populates="group", cascade="all, delete-orphan")
    terms: Mapped[list["SharingTerms"]] = relationship(back_populates="group", cascade="all, delete-orphan",
                                                       order_by="SharingTerms.effective_from")
    periods: Mapped[list["SharingPeriod"]] = relationship(back_populates="group", cascade="all, delete-orphan",
                                                          order_by="SharingPeriod.starts_on")
    closures: Mapped[list["SharingClosure"]] = relationship(back_populates="group", cascade="all, delete-orphan",
                                                            order_by="SharingClosure.created_at")
    transactions: Mapped[list["Transaction"]] = relationship(back_populates="sharing_group")
    created_by: Mapped["User | None"] = relationship(foreign_keys=[created_by_id])


class SharingGroupMember(Base):
    """Line never deleted: a leaving member turns to LEFT (historical data preserved)."""
    __tablename__ = "sharing_group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_sharing_members_group_user"),
        Index("ix_sharing_members_user_id", "user_id"),
        # Only an active member can be leaving: the column is cleared when the member turns to LEFT.
        CheckConstraint("leaves_on IS NULL OR status = 'active'", name="ck_sharing_members_leaves_on_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("sharing_groups.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    status: Mapped[SharingMemberStatus] = mapped_column(
        _pg_enum(SharingMemberStatus, "sharing_member_status"),
        server_default=SharingMemberStatus.INVITED.value, nullable=False)
    invited_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Last day of the period the member leaves after (the calendar month of the request). Set while the leave is
    # pending; the member stays active, with every right, until the closure covering that day.
    leaves_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    group: Mapped["SharingGroup"] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(foreign_keys=[user_id], back_populates="sharing_memberships")


class SharingTerms(Base):
    """Sharing rules. An unanimously accepted proposal becomes the rule in force
    starting from effective_from (always the start of a period, guaranteed by the service)."""
    __tablename__ = "sharing_terms"
    __table_args__ = (
        Index("uq_sharing_terms_one_pending", "group_id", unique=True,
              postgresql_where=text("status = 'pending'")),
        Index("uq_sharing_terms_accepted_effective_from", "group_id", "effective_from", unique=True,
              postgresql_where=text("status = 'accepted' AND NOT period_only")),
        Index("uq_sharing_terms_accepted_period_only", "group_id", "effective_from", unique=True,
              postgresql_where=text("status = 'accepted' AND period_only")),
        ForeignKeyConstraint(
            ["group_id", "target_period_id"], ["sharing_periods.group_id", "sharing_periods.id"],
            name="fk_sharing_terms_target_period", ondelete="SET NULL (target_period_id)", match="SIMPLE",
            use_alter=True,  # sharing_periods.terms_id points back here
        ),
        Index("ix_sharing_terms_target_period_id", "target_period_id",
              postgresql_where=text("target_period_id IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("sharing_groups.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[SharingTermsStatus] = mapped_column(
        _pg_enum(SharingTermsStatus, "sharing_terms_status"),
        server_default=SharingTermsStatus.PENDING.value, nullable=False)

    split_mode: Mapped[SharingSplitMode] = mapped_column(
        _pg_enum(SharingSplitMode, "sharing_split_mode"),
        server_default=SharingSplitMode.EQUAL.value, nullable=False)

    zero_income_policy: Mapped[SharingZeroIncomePolicy] = mapped_column(
        _pg_enum(SharingZeroIncomePolicy, "sharing_zero_income_policy"),
        default=SharingZeroIncomePolicy.REIMBURSE,
        server_default=SharingZeroIncomePolicy.REIMBURSE.value, nullable=False)

    effective_from: Mapped[date] = mapped_column(Date, nullable=False)

    # period_only: governs one past period, never the group's reference rules (see pick_current_terms).
    period_only: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"), nullable=False)
    # The period a proposal aims at; cleared (SET NULL) when that period is deleted.
    target_period_id: Mapped[int | None] = mapped_column(nullable=True)

    proposed_by_id: Mapped[int] = mapped_column(ForeignKey("sharing_group_members.id", ondelete="RESTRICT"),
                                                nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    group: Mapped["SharingGroup"] = relationship(back_populates="terms")
    shares: Mapped[list["SharingTermsShare"]] = relationship(back_populates="terms", cascade="all, delete-orphan")
    votes: Mapped[list["SharingTermsVote"]] = relationship(back_populates="terms", cascade="all, delete-orphan")
    proposed_by: Mapped["SharingGroupMember"] = relationship(foreign_keys=[proposed_by_id])


class SharingTermsShare(Base):
    """One line per participant. manual: weight (percent, a sum = 100 verified by the service).
    equal and income_prorata carry no value: an income_prorata split weighs the incomes allocated to each period."""
    __tablename__ = "sharing_terms_shares"
    __table_args__ = (
        UniqueConstraint("terms_id", "member_id", name="uq_sharing_terms_shares_terms_member"),
        CheckConstraint("weight IS NULL OR (weight >= 0 AND weight <= 100)", name="ck_sharing_terms_shares_weight"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    terms_id: Mapped[int] = mapped_column(ForeignKey("sharing_terms.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int] = mapped_column(ForeignKey("sharing_group_members.id", ondelete="RESTRICT"),
                                           nullable=False)
    weight: Mapped[Decimal | None] = mapped_column(Numeric(7, 4), nullable=True)

    terms: Mapped["SharingTerms"] = relationship(back_populates="shares")
    member: Mapped["SharingGroupMember"] = relationship()


class SharingTermsVote(Base):
    """Unanimous: accepted when all active members have approved = true; refused => rejected."""
    __tablename__ = "sharing_terms_votes"
    __table_args__ = (
        UniqueConstraint("terms_id", "member_id", name="uq_sharing_terms_votes_terms_member"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    terms_id: Mapped[int] = mapped_column(ForeignKey("sharing_terms.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int] = mapped_column(ForeignKey("sharing_group_members.id", ondelete="RESTRICT"),
                                           nullable=False)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False)
    voted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    terms: Mapped["SharingTerms"] = relationship(back_populates="votes")
    member: Mapped["SharingGroupMember"] = relationship()


class SharingPeriod(Base):
    __tablename__ = "sharing_periods"
    __table_args__ = (
        CheckConstraint("ends_on >= starts_on", name="ck_sharing_periods_range"),
        UniqueConstraint("group_id", "starts_on", name="uq_sharing_periods_group_starts_on"),
        # No overlap of periods within a group (btree_gist extension).
        ExcludeConstraint(
            ("group_id", "="),
            (text("daterange(starts_on, ends_on, '[]')"), "&&"),
            using="gist",
            name="ex_sharing_periods_no_overlap",
        ),
        UniqueConstraint("group_id", "id", name="uq_sharing_periods_group_id_id"),
        Index("ix_sharing_periods_group_range", "group_id", "starts_on", "ends_on"),
        # The closure that claimed the period. MATCH SIMPLE + SET NULL (column): losing the closure frees the
        # period, never the group.
        ForeignKeyConstraint(
            ["group_id", "closure_id"], ["sharing_closures.group_id", "sharing_closures.id"],
            name="fk_sharing_periods_closure", ondelete="SET NULL (closure_id)", match="SIMPLE",
        ),
        Index("ix_sharing_periods_closure_id", "closure_id", postgresql_where=text("closure_id IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("sharing_groups.id", ondelete="CASCADE"), nullable=False)
    terms_id: Mapped[int] = mapped_column(ForeignKey("sharing_terms.id", ondelete="RESTRICT"), nullable=False)
    starts_on: Mapped[date] = mapped_column(Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(Date, nullable=False)  # inclusive
    status: Mapped[SharingPeriodStatus] = mapped_column(
        _pg_enum(SharingPeriodStatus, "sharing_period_status"),
        server_default=SharingPeriodStatus.OPEN.value, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closure_id: Mapped[int | None] = mapped_column(nullable=True)

    group: Mapped["SharingGroup"] = relationship(back_populates="periods")
    terms: Mapped["SharingTerms"] = relationship(foreign_keys=[terms_id])
    balances: Mapped[list["SharingPeriodBalance"]] = relationship(back_populates="period",
                                                                  cascade="all, delete-orphan")
    # Only the id is joined: group_id is already shared with `group` (the composite FK checks it in the database).
    closure: Mapped["SharingClosure | None"] = relationship(
        back_populates="periods", foreign_keys=[closure_id], primaryjoin="SharingPeriod.closure_id == SharingClosure.id")


class SharingPeriodBalance(Base):
    """
    Snapshot fixed on closure. Every amount is signed: > 0 means the member must receive.

    net = paid_amount - due_amount + carried_in_amount
    residual = net - settled_amount = carried_out_amount + waived_amount

    Periods closed together form a chain, oldest first: the residual of each one but the last is carried into the
    next one. Only the last residual meets the policy of the closure: carried out to the period that follows, or waived.
    """
    __tablename__ = "sharing_period_balances"
    __table_args__ = (
        UniqueConstraint("period_id", "member_id", name="uq_sharing_period_balances_period_member"),
        CheckConstraint(
            "paid_amount - due_amount + carried_in_amount - settled_amount = carried_out_amount + waived_amount",
            name="ck_sharing_period_balances_residual"),
        CheckConstraint("carried_out_amount = 0 OR waived_amount = 0", name="ck_sharing_period_balances_one_outcome"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    period_id: Mapped[int] = mapped_column(ForeignKey("sharing_periods.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int] = mapped_column(ForeignKey("sharing_group_members.id", ondelete="RESTRICT"),
                                           nullable=False)
    paid_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    due_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    carried_in_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), server_default="0", nullable=False)
    settled_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), server_default="0",
                                                    nullable=False)  # received - sent
    carried_out_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), server_default="0", nullable=False)
    waived_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), server_default="0", nullable=False)

    period: Mapped["SharingPeriod"] = relationship(back_populates="balances")
    member: Mapped["SharingGroupMember"] = relationship()


class SharingClosure(Base):
    """
    The members' decision to close a chronological run of past periods together, after the transfers they
    made outside the application. The periods that belong to it carry its id. Unanimous: it completes when every
    active member confirmed and every declared transfer has its receiving account. One at a time per group.
    """
    __tablename__ = "sharing_closures"
    __table_args__ = (
        UniqueConstraint("group_id", "id", name="uq_sharing_closures_group_id_id"),
        Index("uq_sharing_closures_one_active", "group_id", unique=True,
              postgresql_where=text("status IN ('pending', 'suspended')")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("sharing_groups.id", ondelete="CASCADE"), nullable=False)
    status: Mapped[SharingClosureStatus] = mapped_column(
        _pg_enum(SharingClosureStatus, "sharing_closure_status"),
        server_default=SharingClosureStatus.PENDING.value, nullable=False)
    remainder_policy: Mapped[SharingRemainderPolicy] = mapped_column(
        _pg_enum(SharingRemainderPolicy, "sharing_remainder_policy"),
        default=SharingRemainderPolicy.CARRY, server_default=SharingRemainderPolicy.CARRY.value, nullable=False)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("sharing_group_members.id", ondelete="RESTRICT"),
                                               nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)  # completed or cancelled

    group: Mapped["SharingGroup"] = relationship(back_populates="closures")
    created_by: Mapped["SharingGroupMember"] = relationship(foreign_keys=[created_by_id])
    periods: Mapped[list["SharingPeriod"]] = relationship(
        back_populates="closure", order_by="SharingPeriod.starts_on", foreign_keys="SharingPeriod.closure_id",
        primaryjoin="SharingClosure.id == SharingPeriod.closure_id")
    settlements: Mapped[list["SharingSettlement"]] = relationship(
        back_populates="closure", cascade="all, delete-orphan", order_by="SharingSettlement.id")
    confirmations: Mapped[list["SharingClosureConfirmation"]] = relationship(
        back_populates="closure", cascade="all, delete-orphan")


class SharingClosureConfirmation(Base):
    __tablename__ = "sharing_closure_confirmations"
    __table_args__ = (
        UniqueConstraint("closure_id", "member_id", name="uq_sharing_closure_conf_closure_member"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    closure_id: Mapped[int] = mapped_column(ForeignKey("sharing_closures.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int] = mapped_column(ForeignKey("sharing_group_members.id", ondelete="RESTRICT"),
                                           nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                   nullable=False)

    closure: Mapped["SharingClosure"] = relationship(back_populates="confirmations")
    member: Mapped["SharingGroupMember"] = relationship()


class SharingSettlement(Base):
    """
    A transfer the debtor made outside the application and declares for a closure. The amount is free (rounding,
    partial payment, overpayment): what is still due afterwards follows the policy of the closure.
    """
    __tablename__ = "sharing_settlements"
    __table_args__ = (
        CheckConstraint("from_member_id <> to_member_id", name="ck_sharing_settlements_distinct_members"),
        CheckConstraint("amount > 0 AND suggested_amount > 0", name="ck_sharing_settlements_positive"),
        Index("ix_sharing_settlements_closure_id", "closure_id"),
        Index("ix_sharing_settlements_transaction_id", "transaction_id", unique=True),
        CheckConstraint(
            "status IN ('requested', 'cancelled') OR (to_account_id IS NOT NULL AND transaction_id IS NOT NULL)",
            name="ck_sharing_settlements_account_when_active"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)
    closure_id: Mapped[int] = mapped_column(ForeignKey("sharing_closures.id", ondelete="CASCADE"), nullable=False)
    from_member_id: Mapped[int] = mapped_column(ForeignKey("sharing_group_members.id", ondelete="RESTRICT"),
                                                nullable=False)
    to_member_id: Mapped[int] = mapped_column(ForeignKey("sharing_group_members.id", ondelete="RESTRICT"),
                                              nullable=False)
    suggested_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    status: Mapped[SharingSettlementStatus] = mapped_column(
        _pg_enum(SharingSettlementStatus, "sharing_settlement_status"),
        server_default=SharingSettlementStatus.REQUESTED.value, nullable=False)
    from_account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=False)
    to_account_id: Mapped[int | None] = mapped_column(ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True)

    # SET NULL: a canceled settlement leaves an ordinary transaction that its owners may delete. A live one is
    # locked by the application, and the CHECK above refuses a live settlement without its transaction.
    transaction_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id", ondelete="SET NULL"),
                                                       nullable=True)
    transferred_on: Mapped[date] = mapped_column(Date, nullable=False)  # the date on the members' bank accounts

    from_account: Mapped["Account"] = relationship(foreign_keys=[from_account_id])
    to_account: Mapped["Account | None"] = relationship(foreign_keys=[to_account_id])

    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    closure: Mapped["SharingClosure"] = relationship(back_populates="settlements")
    from_member: Mapped["SharingGroupMember"] = relationship(foreign_keys=[from_member_id])
    to_member: Mapped["SharingGroupMember"] = relationship(foreign_keys=[to_member_id])
    transaction: Mapped["Transaction | None"] = relationship()


class SharingIncomeAllocation(Base):
    """Part of an income transaction counted as a member's income in a group's income_prorata split.

    A transaction can feed several groups (one row per group). The amount is chosen by the
    member and capped by the service at the transaction amount. That the member belongs to the
    group and owns the transaction is guaranteed by the service, not by a constraint.
    """
    __tablename__ = "sharing_income_allocations"
    __table_args__ = (
        UniqueConstraint("group_id", "transaction_id", name="uq_sharing_income_alloc_group_transaction"),
        CheckConstraint("amount > 0", name="ck_sharing_income_alloc_positive"),
        Index("ix_sharing_income_alloc_group_member", "group_id", "member_id"),
        Index("ix_sharing_income_alloc_transaction_id", "transaction_id"),
        ForeignKeyConstraint(
            ["group_id", "period_id"], ["sharing_periods.group_id", "sharing_periods.id"],
            name="fk_sharing_income_alloc_period", ondelete="SET NULL (period_id)", match="SIMPLE",
        ),
        Index("ix_sharing_income_alloc_period_id", "period_id", postgresql_where=text("period_id IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)
    group_id: Mapped[int] = mapped_column(ForeignKey("sharing_groups.id", ondelete="CASCADE"), nullable=False)
    member_id: Mapped[int] = mapped_column(ForeignKey("sharing_group_members.id", ondelete="RESTRICT"),
                                           nullable=False)
    transaction_id: Mapped[int] = mapped_column(ForeignKey("transactions.id", ondelete="CASCADE"), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    period_id: Mapped[int | None] = mapped_column(nullable=True)

    group: Mapped["SharingGroup"] = relationship()
    member: Mapped["SharingGroupMember"] = relationship()
    transaction: Mapped["Transaction"] = relationship(back_populates="sharing_income_allocations")