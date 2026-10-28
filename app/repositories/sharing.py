from collections import defaultdict
from collections.abc import Sequence, Collection
from datetime import date, datetime
from decimal import Decimal
from typing import Iterable
from uuid import UUID

from sqlalchemy import select, func, delete, update, exists
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from app.models import SharingGroup, SharingPeriod, SharingGroupMember, User, SharingTerms, SharingTermsShare, \
    SharingTermsVote, Transaction, Posting, SharingMemberStatus, SharingTermsStatus, SharingPeriodStatus, \
    SharingSplitMode, SharingIncomeAllocation, SharingZeroIncomePolicy, \
    RecurringTransaction, SharingClosure, SharingClosureStatus, SharingRemainderPolicy, SharingSettlement, \
    SharingClosureConfirmation, SharingSettlementStatus, Account, AccountHolder
from app.repositories.access import can_access_sharing_group
from app.domain.errors import NotFoundError

# Members -> user -> profile, terms -> shares/votes/proposer. Periods and closures are loaded separately, in bulk.
SHARING_GROUPS_DISPLAY_OPTIONS: tuple[ORMOption, ...] = (
    selectinload(SharingGroup.created_by),

    selectinload(SharingGroup.members)
    .selectinload(SharingGroupMember.user)
    .selectinload(User.profile),

    selectinload(SharingGroup.terms)
    .selectinload(SharingTerms.proposed_by)
    .selectinload(SharingGroupMember.user),

    selectinload(SharingGroup.terms)
    .selectinload(SharingTerms.shares)
    .selectinload(SharingTermsShare.member)
    .selectinload(SharingGroupMember.user),

    selectinload(SharingGroup.terms)
    .selectinload(SharingTerms.votes)
    .selectinload(SharingTermsVote.member)
    .selectinload(SharingGroupMember.user),
)


def list_accessible_sharing_groups(db: Session, user_id: int) -> Sequence[SharingGroup]:
    return db.scalars(
        select(SharingGroup)
        .where(can_access_sharing_group(user_id))
        .options(*SHARING_GROUPS_DISPLAY_OPTIONS)
        .order_by(SharingGroup.updated_at.desc())
    ).all()


def load_paid_totals(
        db: Session,
        period_ids: Sequence[int],
) -> dict[int, dict[int, Decimal]]:
    if not period_ids:
        return {}

    rows = db.execute(
        select(
            Transaction.sharing_period_id, Posting.attributed_to_id,
            -func.sum(Posting.amount))
        .select_from(Transaction)
        .join(Posting, Posting.transaction_id == Transaction.id)
        .where(
            Transaction.sharing_period_id.in_(period_ids),
            Posting.attributed_to_id.is_not(None),
            Posting.account_id.is_not(None),
        )
        .group_by(
            Transaction.sharing_period_id,
            Posting.attributed_to_id
        )
    ).all()

    totals: defaultdict[int, dict[int, Decimal]] = defaultdict(dict)
    for period_id, user_id, paid in rows:
        totals[period_id][user_id] = paid

    return dict(totals)


def add_sharing_group(
        db: Session,
        *,
        user_id: int,
        name: str,
        currency: str,
) -> SharingGroup:
    group = SharingGroup(
        name=name,
        currency=currency,
        created_by_id=user_id,
    )
    db.add(group)
    db.flush()

    return group


def delete_sharing_group(
        db: Session,
        *,
        group: SharingGroup,
) -> None:
    db.delete(group)
    db.flush()


def add_sharing_group_member(
        db: Session,
        *,
        group_id: int,
        user_id: int,
        status: SharingMemberStatus = SharingMemberStatus.INVITED,
        joined_at: datetime | None = None,
        invited_by_id: int | None = None,
) -> SharingGroupMember:
    member = SharingGroupMember(group_id=group_id, user_id=user_id, status=status, joined_at=joined_at,
                                invited_by_id=invited_by_id)
    db.add(member)
    db.flush()
    return member


def add_initial_terms(
        db: Session,
        *,
        group_id: int,
        member_id: int,
        effective_from: date,
        now: datetime,
) -> SharingTerms:
    """Default rules of a new group: equal split, accepted by its only member"""
    terms = SharingTerms(
        group_id=group_id,
        status=SharingTermsStatus.ACCEPTED,
        split_mode=SharingSplitMode.EQUAL,
        effective_from=effective_from,
        proposed_by_id=member_id,
        decided_at=now,
        shares=[SharingTermsShare(member_id=member_id)],
        votes=[SharingTermsVote(member_id=member_id, approved=True)],
    )
    db.add(terms)
    db.flush()
    return terms


def add_sharing_period(
        db: Session,
        *,
        group_id: int,
        terms_id: int,
        starts_on: date,
        ends_on: date,
) -> SharingPeriod:
    period = SharingPeriod(group_id=group_id, terms_id=terms_id, starts_on=starts_on, ends_on=ends_on)
    db.add(period)
    db.flush()
    return period


def get_accessible_sharing_group(db: Session, user_id: int, public_id: UUID, *,
                                 for_update: bool = False) -> SharingGroup:
    stmt = (
        select(SharingGroup)
        .where(SharingGroup.public_id == public_id, can_access_sharing_group(user_id))
        .options(*SHARING_GROUPS_DISPLAY_OPTIONS)
        .execution_options(populate_existing=True)
    )
    if for_update:
        stmt = stmt.with_for_update(of=SharingGroup)

    group = db.scalar(stmt)
    if group is None:
        raise NotFoundError("Sharing group not found")
    return group


def find_latest_sharing_period(db: Session, group_id: int) -> SharingPeriod | None:
    return db.scalar(
        select(SharingPeriod)
        .where(SharingPeriod.group_id == group_id)
        .order_by(SharingPeriod.ends_on.desc())
        .limit(1)
    )


def add_sharing_terms(
        db: Session,
        *,
        group_id: int,
        proposer_member_id: int,
        split_mode: SharingSplitMode,
        zero_income_policy: SharingZeroIncomePolicy,
        effective_from: date,
        shares: Iterable[SharingTermsShare],
        status: SharingTermsStatus,
        decided_at: datetime | None,
        period_only: bool = False,
        target_period_id: int | None = None,
) -> SharingTerms:
    """A proposal, with the proposer's approval recorded as its first vote"""
    terms = SharingTerms(
        group_id=group_id,
        status=status,
        split_mode=split_mode,
        zero_income_policy=zero_income_policy,
        effective_from=effective_from,
        period_only=period_only,
        target_period_id=target_period_id,
        proposed_by_id=proposer_member_id,
        decided_at=decided_at,
        shares=list(shares),
        votes=[SharingTermsVote(member_id=proposer_member_id, approved=True)],
    )
    db.add(terms)
    db.flush()
    return terms


def add_sharing_terms_vote(db: Session, *, terms_id: int, member_id: int, approved: bool) -> SharingTermsVote:
    vote = SharingTermsVote(terms_id=terms_id, member_id=member_id, approved=approved)
    db.add(vote)
    db.flush()
    return vote


def load_income_totals(db: Session, period_ids: Collection[int]) -> dict[int, dict[int, Decimal]]:
    """Income allocated per period id, then per member id."""
    if not period_ids:
        return {}

    rows = db.execute(
        select(
            SharingIncomeAllocation.period_id, SharingIncomeAllocation.member_id,
            func.sum(SharingIncomeAllocation.amount))
        .where(SharingIncomeAllocation.period_id.in_(period_ids))
        .group_by(SharingIncomeAllocation.period_id, SharingIncomeAllocation.member_id)
    ).all()

    totals: defaultdict[int, dict[int, Decimal]] = defaultdict(dict)
    for period_id, member_id, total in rows:
        totals[period_id][member_id] = total

    return dict(totals)


def get_accessible_sharing_groups(
        db: Session, user_id: int, public_ids: Collection[UUID], *, for_update: bool = False,
) -> dict[UUID, SharingGroup]:
    """Groups by public id, locked in id order (no deadlock between two writers). Any missing one is a 404."""
    stmt = (
        select(SharingGroup)
        .where(SharingGroup.public_id.in_(public_ids), can_access_sharing_group(user_id))
        .options(selectinload(SharingGroup.members))
        .order_by(SharingGroup.id)
        .execution_options(populate_existing=True)
    )
    if for_update:
        stmt = stmt.with_for_update(of=SharingGroup)

    groups = {group.public_id: group for group in db.scalars(stmt)}
    if len(groups) != len(set(public_ids)):
        raise NotFoundError("Sharing group not found")
    return groups


def _closure_load_options() -> tuple[ORMOption, ...]:
    """Everything serialize_sharing_closure reads: confirmations and transfers with their accounts and transaction."""
    settlements = selectinload(SharingClosure.settlements)
    return (
        selectinload(SharingClosure.confirmations),
        settlements.selectinload(SharingSettlement.from_account),
        settlements.selectinload(SharingSettlement.to_account),
        settlements.selectinload(SharingSettlement.transaction),
    )


def list_closures(db: Session, group_ids: Collection[int]) -> dict[int, list[SharingClosure]]:
    """Every closure per group id, oldest first, with their confirmations."""
    closures = db.scalars(
        select(SharingClosure)
        .where(SharingClosure.group_id.in_(group_ids))
        .order_by(SharingClosure.group_id, SharingClosure.created_at, SharingClosure.id)
        .options(*_closure_load_options())
    ).all()

    result: defaultdict[int, list[SharingClosure]] = defaultdict(list)
    for closure in closures:
        result[closure.group_id].append(closure)
    return dict(result)


def find_group_closure(db: Session, group_id: int, public_id: UUID) -> SharingClosure | None:
    return db.scalar(
        select(SharingClosure)
        .where(SharingClosure.group_id == group_id, SharingClosure.public_id == public_id)
        .options(*_closure_load_options())
    )


def find_active_closure(db: Session, group_id: int) -> SharingClosure | None:
    """The closure in progress (at most one per group, the database enforces it)."""
    return db.scalar(
        select(SharingClosure)
        .where(
            SharingClosure.group_id == group_id,
            SharingClosure.status.in_((SharingClosureStatus.PENDING, SharingClosureStatus.SUSPENDED)),
        )
        .options(*_closure_load_options())
    )


def suspend_pending_closure(db: Session, group_id: int, period_ids: Collection[int]) -> bool:
    """
    A write moved the balances of these periods: the pending closure that claimed one of them is suspended and
    nobody confirmed it anymore. The group must be locked by the caller, like every writer of the group.
    """
    if not period_ids:
        return False

    claimed = select(SharingPeriod.closure_id).where(
        SharingPeriod.id.in_(period_ids), SharingPeriod.closure_id.is_not(None))
    closure = db.scalar(
        select(SharingClosure).where(
            SharingClosure.group_id == group_id,
            SharingClosure.status == SharingClosureStatus.PENDING,
            SharingClosure.id.in_(claimed),
        )
    )
    if closure is None:
        return False

    closure.status = SharingClosureStatus.SUSPENDED
    db.execute(delete(SharingClosureConfirmation).where(SharingClosureConfirmation.closure_id == closure.id))
    db.expire(closure, ["confirmations"])
    return True


def cancel_closure(db: Session, closure: SharingClosure, now: datetime) -> None:
    """
    Gives up a closure that is not decided: its periods are free again and its transfers are cancelled. A transfer
    that was accepted stays in the members' accounts as an ordinary transaction: it really happened.
    """
    for settlement in closure.settlements:
        settlement.status = SharingSettlementStatus.CANCELLED
    closure.status = SharingClosureStatus.CANCELLED
    closure.decided_at = now
    release_closure_periods(db, closure.id)


def cancel_active_closure(db: Session, group_id: int, now: datetime) -> bool:
    """Cancels the closure in progress, if any. The group must be locked by the caller."""
    closure = find_active_closure(db, group_id)
    if closure is None:
        return False
    cancel_closure(db, closure, now)
    return True


def add_closure(
        db: Session, *, group_id: int, created_by_id: int, remainder_policy: SharingRemainderPolicy,
) -> SharingClosure:
    closure = SharingClosure(group_id=group_id, created_by_id=created_by_id, remainder_policy=remainder_policy)
    db.add(closure)
    db.flush()
    return closure


def release_closure_periods(db: Session, closure_id: int) -> None:
    """A canceled closure keeps no period: they are free to be claimed by the next one."""
    db.execute(update(SharingPeriod).where(SharingPeriod.closure_id == closure_id).values(closure_id=None))


def list_open_periods(db: Session, group_ids: Collection[int]) -> dict[int, list[SharingPeriod]]:
    """Open periods per group id, oldest first, with the shares of their rules."""
    periods = db.scalars(
        select(SharingPeriod)
        .where(SharingPeriod.group_id.in_(group_ids), SharingPeriod.status == SharingPeriodStatus.OPEN)
        .order_by(SharingPeriod.group_id, SharingPeriod.starts_on)
        .options(selectinload(SharingPeriod.terms).selectinload(SharingTerms.shares))
    ).all()

    result: defaultdict[int, list[SharingPeriod]] = defaultdict(list)
    for period in periods:
        result[period.group_id].append(period)
    return dict(result)


def list_periods(db: Session, group_ids: Collection[int]) -> dict[int, list[SharingPeriod]]:
    """Every period per group id, oldest first, with their balance snapshot and the shares of their rules."""
    periods = db.scalars(
        select(SharingPeriod)
        .where(SharingPeriod.group_id.in_(group_ids))
        .order_by(SharingPeriod.group_id, SharingPeriod.starts_on)
        .options(
            selectinload(SharingPeriod.balances),
            selectinload(SharingPeriod.terms).selectinload(SharingTerms.shares),
        )
    ).all()

    result: defaultdict[int, list[SharingPeriod]] = defaultdict(list)
    for period in periods:
        result[period.group_id].append(period)
    return dict(result)


def lock_sharing_groups(db: Session, group_ids: Collection[int]) -> None:
    """Serializes with the other writers of these groups, locked by ascending id like every writer: no deadlock."""
    if not group_ids:
        return
    db.execute(
        select(SharingGroup.id).where(SharingGroup.id.in_(group_ids)).order_by(SharingGroup.id).with_for_update()
    )


def find_group_member(db: Session, group_id: int, user_id: int) -> SharingGroupMember | None:
    return db.scalar(
        select(SharingGroupMember).where(SharingGroupMember.group_id == group_id, SharingGroupMember.user_id == user_id)
    )


def find_period_status(db: Session, period_id: int) -> SharingPeriodStatus | None:
    return db.scalar(select(SharingPeriod.status).where(SharingPeriod.id == period_id))


def find_income_allocation(db: Session, group_id: int, transaction_id: int) -> SharingIncomeAllocation | None:
    return db.scalar(
        select(SharingIncomeAllocation).where(
            SharingIncomeAllocation.group_id == group_id,
            SharingIncomeAllocation.transaction_id == transaction_id,
        )
    )


def add_income_allocation(
        db: Session, *, group_id: int, member_id: int, transaction_id: int, amount: Decimal,
        period_id: int | None = None,
) -> SharingIncomeAllocation:
    allocation = SharingIncomeAllocation(
        group_id=group_id, member_id=member_id, transaction_id=transaction_id, amount=amount, period_id=period_id,
    )
    db.add(allocation)
    db.flush()
    return allocation


def list_income_allocations(
        db: Session,
        group_id: int,
        limit: int,
        offset: int,
        period_id: int | None = None,
) -> tuple[int, Sequence[SharingIncomeAllocation]]:
    """Every member's allocations in the group: the incomes behind an income_prorata split are shared."""
    query = select(SharingIncomeAllocation).join(SharingIncomeAllocation.transaction).where(
        SharingIncomeAllocation.group_id == group_id)
    if period_id is not None:
        query = query.where(SharingIncomeAllocation.period_id == period_id)

    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0

    allocations = db.scalars(
        query
        .options(
            selectinload(SharingIncomeAllocation.transaction).selectinload(Transaction.postings),
            selectinload(SharingIncomeAllocation.member).selectinload(SharingGroupMember.user),
        )
        .order_by(Transaction.booked_on.desc(), SharingIncomeAllocation.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return total, allocations


def delete_income_allocations(db: Session, group_id: int) -> None:
    db.execute(
        delete(SharingIncomeAllocation)
        .where(SharingIncomeAllocation.group_id == group_id)
    )


def load_period_statuses(db: Session, period_ids: Collection[int]) -> dict[int, SharingPeriodStatus]:
    if not period_ids:
        return {}
    rows = db.execute(
        select(SharingPeriod.id, SharingPeriod.status).where(SharingPeriod.id.in_(period_ids))
    )
    return {period_id: status for period_id, status in rows}


def detach_group_transactions(db: Session, group_id: int) -> None:
    """
    Unlinks every transaction (and recurring rule) of the group. The payer goes with the link: it only
    exists on shared transactions. Postings first: they are found through the link about to be cleared.
    """
    shared_ids = select(Transaction.id).where(Transaction.sharing_group_id == group_id)
    db.execute(
        update(Posting)
        .where(Posting.transaction_id.in_(shared_ids), Posting.account_id.is_not(None))
        .values(attributed_to_id=None)
    )
    # Both columns together: a period cannot stay without its group (CHECK), and the composite foreign key is
    # MATCH SIMPLE, so it checks nothing once one of its columns is NULL.
    db.execute(
        update(Transaction)
        .where(Transaction.sharing_group_id == group_id)
        .values(sharing_group_id=None, sharing_period_id=None)
    )
    db.execute(
        update(RecurringTransaction)
        .where(RecurringTransaction.sharing_group_id == group_id)
        .values(sharing_group_id=None)
    )


def list_period_starts(db: Session, group_id: int) -> list[date]:
    return list(db.scalars(select(SharingPeriod.starts_on).where(SharingPeriod.group_id == group_id)))


def find_current_sharing_period(db: Session, group_id: int, today: date) -> SharingPeriod | None:
    """The latest period that has started whether it is over: future periods are never the reference."""
    return db.scalar(
        select(SharingPeriod)
        .where(SharingPeriod.group_id == group_id, SharingPeriod.starts_on <= today)
        .order_by(SharingPeriod.starts_on.desc())
        .limit(1)
    )


def find_sharing_group_for_update(db: Session, group_id: int) -> SharingGroup | None:
    """The locked group with its rules, for the scheduled job (no user, hence no access predicate)."""
    return db.scalar(
        select(SharingGroup)
        .where(SharingGroup.id == group_id)
        .options(selectinload(SharingGroup.terms))
        .with_for_update(of=SharingGroup)
        .execution_options(populate_existing=True)
    )


def find_group_period(db: Session, group_id: int, period_public_id: UUID) -> SharingPeriod | None:
    return db.scalar(
        select(SharingPeriod).where(SharingPeriod.group_id == group_id, SharingPeriod.public_id == period_public_id)
    )


def attach_orphan_transactions(db: Session, group_id: int) -> None:
    """Gives their period to the shared expenses that waited for one: the open period covering their date."""
    db.execute(
        update(Transaction)
        .where(
            Transaction.sharing_group_id == group_id,
            Transaction.sharing_period_id.is_(None),
            SharingPeriod.group_id == group_id,
            SharingPeriod.status == SharingPeriodStatus.OPEN,
            Transaction.booked_on.between(SharingPeriod.starts_on, SharingPeriod.ends_on),
        )
        .values(sharing_period_id=SharingPeriod.id)
        .execution_options(synchronize_session=False)
    )


def attach_orphan_income_allocations(db: Session, group_id: int) -> None:
    """Same for income allocations, by the date of the income they come from."""
    db.execute(
        update(SharingIncomeAllocation)
        .where(
            SharingIncomeAllocation.group_id == group_id,
            SharingIncomeAllocation.period_id.is_(None),
            Transaction.id == SharingIncomeAllocation.transaction_id,
            SharingPeriod.group_id == group_id,
            SharingPeriod.status == SharingPeriodStatus.OPEN,
            Transaction.booked_on.between(SharingPeriod.starts_on, SharingPeriod.ends_on),
        )
        .values(period_id=SharingPeriod.id)
        .execution_options(synchronize_session=False)
    )


def delete_sharing_periods(db: Session, period_ids: Collection[int]) -> None:
    """Core delete: the database clears the period of what still points to it (SET NULL), the ORM would not."""
    db.execute(
        delete(SharingPeriod).where(SharingPeriod.id.in_(period_ids)).execution_options(synchronize_session=False)
    )


def list_group_ids_to_sync(db: Session, today: date) -> Sequence[int]:
    """
    Groups the period job has something to do for: no period covers today, whether the last one is over or the
    month of today was deleted while it was still in the future. Archived groups are left alone.
    """
    uncovered = ~exists().where(
        SharingPeriod.group_id == SharingGroup.id, SharingPeriod.starts_on <= today, SharingPeriod.ends_on >= today)
    return db.scalars(
        select(SharingGroup.id)
        .where(SharingGroup.archived_at.is_(None), uncovered)
        .order_by(SharingGroup.id)
    ).all()


def list_leave_blockers(
        db: Session, *, group_id: int, member: SharingGroupMember, leaves_on: date,
) -> tuple[list[UUID], list[UUID]]:
    """
    Public ids of what keeps the member in the periods after `leaves_on`: the group's expenses he paid or that were
    paid from an account he holds (a joint account), and the incomes he allocated to the group (an allocation
    follows the date of its income).
    """
    paid_or_held = (Posting.attributed_to_id == member.user_id) | Posting.account.has(
        Account.holders.any(AccountHolder.user_id == member.user_id))
    expenses = db.scalars(
        select(Transaction.public_id)
        .where(
            Transaction.sharing_group_id == group_id,
            Transaction.booked_on > leaves_on,
            Transaction.postings.any(Posting.account_id.is_not(None) & paid_or_held),
        )
        .order_by(Transaction.booked_on, Transaction.id)
    ).all()
    incomes = db.scalars(
        select(Transaction.public_id)
        .join(SharingIncomeAllocation, SharingIncomeAllocation.transaction_id == Transaction.id)
        .where(
            SharingIncomeAllocation.group_id == group_id,
            SharingIncomeAllocation.member_id == member.id,
            Transaction.booked_on > leaves_on,
        )
        .order_by(Transaction.booked_on, Transaction.id)
    ).all()
    return list(expenses), list(incomes)
