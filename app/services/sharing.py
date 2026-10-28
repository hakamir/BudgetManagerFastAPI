from collections.abc import Sequence
from datetime import date, datetime, timezone
from typing import Mapping, assert_never
from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.sharing import SharingGroupOut, SharingGroupWrite, SharingInviteWrite, SharingInvitationOut, \
    SharingInvitationWrite, SharingTermsWrite, SharingTermsVoteWrite, SharingIncomeAllocationOut, \
    SharingIncomeAllocationWrite, SharingTransactionsWrite, SharingTransactionsChangedOut, SharingPeriodSyncOut, \
    SharingPeriodsWrite, SharingLeaveWrite, SharingIncomeAllocationsOut

import app.repositories.sharing as sharing_repo
import app.repositories.users as user_repo
import app.repositories.transactions as transaction_repo

from app.serializers.sharing import serialize_sharing_group, serialize_income_allocation, serialize_income_allocations

from app.models import SharingMemberStatus, SharingGroup, SharingGroupMember, SharingTermsStatus, \
    SharingPeriod, SharingTerms, SharingPeriodStatus, SharingIncomeAllocation

import app.domain.sharing as sharing_domain
from app.domain.errors import NotFoundError, InvalidInputError, ConflictError


def list_sharing_groups(db: Session, user_id: int, today: date | None = None) -> list[SharingGroupOut]:
    today = today or date.today()

    groups = sharing_repo.list_accessible_sharing_groups(db, user_id)

    if not groups:
        return []

    return _serialize_groups(db, user_id=user_id, groups=groups, today=today)


def _serialize_groups(
        db: Session,
        user_id: int,
        groups: Sequence[SharingGroup],
        today: date
) -> list[SharingGroupOut]:
    group_ids = [group.id for group in groups]
    periods = sharing_repo.list_periods(db, group_ids)
    closures = sharing_repo.list_closures(db, group_ids)

    # One grouped query each. A closed period is read from its snapshot, its live totals are not used.
    period_ids = [period.id for group_periods in periods.values() for period in group_periods]
    paid_totals = sharing_repo.load_paid_totals(db, period_ids)
    income_totals = sharing_repo.load_income_totals(db, period_ids)

    def own(totals: dict[int, dict], group_periods: Sequence[SharingPeriod]) -> dict[int, dict]:
        # Each group gets the totals of its own periods only: a payer of another group may not be one of its members.
        return {period.id: totals[period.id] for period in group_periods if period.id in totals}

    return [
        serialize_sharing_group(
            group=group,
            today=today,
            current_user_id=user_id,
            periods=periods.get(group.id, []),
            paid_by_user_id_by_period=own(paid_totals, periods.get(group.id, [])),
            income_by_member_by_period=own(income_totals, periods.get(group.id, [])),
            closures=closures.get(group.id, []),
        )
        for group in groups
    ]


def get_sharing_group(
        db: Session,
        *,
        user_id: int,
        public_id: UUID,
        today: date | None = None
) -> SharingGroupOut:
    group = sharing_repo.get_accessible_sharing_group(db, user_id, public_id)
    return _serialize_groups(db, user_id, [group], today or date.today())[0]


def create_sharing_group(
        db: Session,
        *,
        user_id: int,
        payload: SharingGroupWrite,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group = sharing_repo.add_sharing_group(db=db, user_id=user_id, name=payload.name, currency=payload.currency)
    member = sharing_repo.add_sharing_group_member(
        db, group_id=group.id, user_id=user_id, status=SharingMemberStatus.ACTIVE, joined_at=now,
    )
    bounds = sharing_domain.build_first_period(today)
    terms = sharing_repo.add_initial_terms(
        db, group_id=group.id, member_id=member.id, effective_from=bounds.starts_on, now=now
    )
    sharing_repo.add_sharing_period(
        db, group_id=group.id, terms_id=terms.id, starts_on=bounds.starts_on, ends_on=bounds.ends_on
    )

    db.commit()

    return get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def delete_sharing_group(
        db: Session,
        *,
        user_id: int,
        public_id: UUID,
) -> None:
    # Locked: a booking must not slip in between the checks and the deletion.
    group = sharing_repo.get_accessible_sharing_group(db, user_id=user_id, public_id=public_id, for_update=True)
    member = _find_membership(group, user_id)
    sharing_domain.ensure_can_delete_sharing_group(member, group, [period.status for period in group.periods])

    sharing_repo.delete_income_allocations(db, group.id)  # member_id is RESTRICT: they must go before the members
    sharing_repo.detach_group_transactions(db, group.id)
    sharing_repo.delete_sharing_group(db, group=group)
    db.commit()


def _find_membership(group: SharingGroup, user_id: int) -> SharingGroupMember | None:
    return next((member for member in group.members if member.user_id == user_id), None)


def invite_sharing_member(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        payload: SharingInviteWrite,
        today: date | None = None,
) -> SharingGroupOut:
    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id)

    # Accessible group: the caller is necessarily one of its (non-departed) members.
    actor = _find_membership(group, user_id)
    sharing_domain.ensure_can_invite_members(actor.status, archived=group.archived_at is not None)

    invitee = user_repo.find_user_by_email(db, payload.email)
    if invitee is None or not invitee.is_active:
        raise NotFoundError("User not found")

    existing = _find_membership(group, invitee.id)
    sharing_domain.ensure_can_be_invited(existing.status if existing else None)

    if existing is None:
        sharing_repo.add_sharing_group_member(db, group_id=group.id, user_id=invitee.id, invited_by_id=user_id)
    else:
        existing.status = SharingMemberStatus.INVITED
        existing.invited_by_id = user_id
        existing.joined_at = None
        existing.left_at = None

    db.commit()
    return get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def respond_to_invitation(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        payload: SharingInvitationWrite,
        now: datetime | None = None,
        today: date | None = None,
) -> SharingInvitationOut:
    now = now or datetime.now(timezone.utc)
    today = today or date.today()

    # Locked: accepting changes who the rules must cover, like a proposal or a vote.
    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = _find_membership(group, user_id)
    sharing_domain.ensure_can_respond_to_invitation(actor.status, archived=group.archived_at is not None)

    match payload.response:
        case "accept":
            actor.status = SharingMemberStatus.ACTIVE
            actor.joined_at = now
            actor.left_at = None
            # The closure in progress was agreed without the new member: it starts again with everybody.
            sharing_repo.cancel_active_closure(db, group.id, now)
            _cover_new_member(db, group, actor, now, today)
        case "decline":
            actor.status = SharingMemberStatus.LEFT
            actor.joined_at = None
            actor.left_at = now
        case _:
            assert_never(payload.response)

    db.commit()
    return SharingInvitationOut(status=actor.status, joined_at=actor.joined_at, left_at=actor.left_at)


def propose_sharing_terms(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        payload: SharingTermsWrite,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    # Locked: two concurrent proposals must not both pass the "one pending" check.
    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = _find_membership(group, user_id)
    sharing_domain.ensure_can_propose_terms(actor.status, archived=group.archived_at is not None)
    sharing_domain.ensure_no_pending_leave(member.leaves_on for member in group.members)

    active = [member for member in group.members if member.status is SharingMemberStatus.ACTIVE]
    member_id_by_public_id = {member.user.public_id: member.id for member in active}

    requested = []
    for share in payload.shares:
        member_id = member_id_by_public_id.get(share.user_public_id)
        if member_id is None:
            raise InvalidInputError("Shares can only target active members")
        requested.append(sharing_domain.ShareInput(member_id, weight=share.weight))

    target = sharing_repo.find_group_period(db, group.id, payload.target_period_public_id)
    if target is None:
        raise NotFoundError("Sharing period not found")
    sharing_domain.ensure_terms_target_open(target.status)
    period_only = sharing_domain.is_terms_target_past(target, today)

    open_periods = sharing_repo.list_open_periods(db, [group.id]).get(group.id, [])
    active_ids = [member.id for member in active]
    payers_by_period = _payer_member_ids_by_period(db, group, open_periods)

    zero_income_policy = sharing_domain.resolve_zero_income_policy(payload.split_mode, payload.zero_income_policy)
    shares = sharing_domain.build_terms_shares(payload.split_mode, requested, active_ids)

    governed = sharing_domain.pick_governed_periods(open_periods, target, period_only=period_only)
    sharing_domain.ensure_payers_have_share(
        {member_id for period in governed for member_id in payers_by_period.get(period.id, ())}, active_ids,
    )

    sharing_domain.cancel_outdated_pending_terms(group.terms, open_periods, active_ids, payers_by_period, today, now)
    db.flush()  # the canceled proposal must leave the "one pending" index before the insert
    sharing_domain.ensure_terms_can_be_proposed(group.terms)

    terms = sharing_repo.add_sharing_terms(
        db,
        group_id=group.id,
        proposer_member_id=actor.id,
        split_mode=payload.split_mode,
        zero_income_policy=zero_income_policy,
        effective_from=target.starts_on,
        period_only=period_only,
        target_period_id=target.id,
        shares=shares,
        status=SharingTermsStatus.PENDING,
        decided_at=None,
    )
    _settle_terms(db, group, terms, {actor.id: True}, active_ids, open_periods, now)
    db.commit()
    return get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def _require_current_period(db: Session, group_id: int, today: date) -> SharingPeriod:
    period = sharing_repo.find_current_sharing_period(db, group_id, today)
    if period is None:
        raise RuntimeError("A sharing group always has a started period")
    return period


def vote_on_sharing_terms(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        terms_public_id: UUID,
        payload: SharingTermsVoteWrite,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    # Locked: the last two votes must not both miss each other and leave the proposal pending.
    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = _find_membership(group, user_id)

    terms = next((term for term in group.terms if term.public_id == terms_public_id), None)
    if terms is None:
        raise NotFoundError("Sharing terms not found")

    sharing_domain.ensure_can_vote_on_terms(
        actor.status,
        terms.status,
        has_voted=any(vote.member_id == actor.id for vote in terms.votes),
        archived=group.archived_at is not None,
    )

    active_ids = [member.id for member in group.members if member.status is SharingMemberStatus.ACTIVE]
    open_periods = sharing_repo.list_open_periods(db, [group.id]).get(group.id, [])
    payers_by_period = _payer_member_ids_by_period(db, group, open_periods)

    if sharing_domain.is_terms_outdated(terms, open_periods, active_ids, payers_by_period, today):
        raise ConflictError("These rules are outdated: propose them again")

    approvals = {vote.member_id: vote.approved for vote in terms.votes} | {actor.id: payload.approved}
    sharing_repo.add_sharing_terms_vote(db, terms_id=terms.id, member_id=actor.id, approved=payload.approved)
    _settle_terms(db, group, terms, approvals, active_ids, open_periods, now)
    db.commit()
    return get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def _payer_member_ids_by_period(
        db: Session, group: SharingGroup, periods: Sequence[SharingPeriod],
) -> dict[int, set[int]]:
    paid = sharing_repo.load_paid_totals(db, [period.id for period in periods])
    member_id_by_user_id = {member.user_id: member.id for member in group.members}
    return {
        period_id: {member_id_by_user_id[user_id] for user_id in paid_by_user}
        for period_id, paid_by_user in paid.items()
    }


def _settle_terms(
        db: Session,
        group: SharingGroup,
        terms: SharingTerms,
        approvals: Mapping[int, bool],
        active_ids: Sequence[int],
        open_periods: Sequence[SharingPeriod],
        now: datetime,
) -> None:
    """Applies the outcome of the votes: nothing while pending, otherwise the terms are decided."""
    decision = sharing_domain.decide_terms(approvals, active_ids)
    if decision is SharingTermsStatus.PENDING:
        return

    if decision is SharingTermsStatus.ACCEPTED:
        # The target is among the open periods: a proposal whose target is gone is outdated and never settled.
        target = next(period for period in open_periods if period.id == terms.target_period_id)
        sharing_domain.supersede_terms_from(group.terms, terms)
        db.flush()  # free the unique (group, effective_from) slot before the new rules take it
        sharing_domain.rebase_governed_periods(open_periods, target, terms, period_only=terms.period_only)
        governed = sharing_domain.pick_governed_periods(open_periods, target, period_only=bool(terms.period_only))
        sharing_repo.suspend_pending_closure(db, group.id, [period.id for period in governed])

    terms.status = decision
    terms.decided_at = now


def _ensure_allocation_unlocked(db: Session, allocation: SharingIncomeAllocation) -> None:
    """A closed period freezes the incomes it counted. The caller holds the lock of the group."""
    if allocation.period_id is None:
        return
    status = sharing_repo.find_period_status(db, allocation.period_id)
    if status is not None:
        sharing_domain.ensure_sharing_period_open(status)


def list_income_allocations(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        limit: int,
        offset: int,
        period_public_id: UUID | None = None,
) -> SharingIncomeAllocationsOut:
    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id)
    _find_membership(group, user_id)
    period_id = None
    if period_public_id is not None:
        period = sharing_repo.find_group_period(db, group.id, period_public_id)
        if period is None:
            raise NotFoundError("Sharing period not found")
        period_id = period.id
    total, allocations = sharing_repo.list_income_allocations(db, group.id, limit, offset, period_id)
    return serialize_income_allocations(allocations, total, limit, offset)


def update_income_allocation(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        transaction_public_id: UUID,
        payload: SharingIncomeAllocationWrite,
) -> SharingIncomeAllocationOut:
    """Create or replace (PUT) the part of one of the caller's incomes counted in the group's prorata split."""
    # Locked like propose: a proposal must not read the allocations while they change.
    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = _find_membership(group, user_id)
    sharing_domain.ensure_can_allocate_income(actor.status, archived=group.archived_at is not None)

    # 404 unless the caller holds one of the accounts of this transaction. The row is locked after the group (same
    # order as the transaction service): an income feeds groups that are locked separately, and its cap is shared.
    [transaction] = transaction_repo.get_accessible_transactions(db, user_id, [transaction_public_id], for_update=True)
    db.expire(transaction, ["sharing_income_allocations"])  # read again under the lock
    sharing_domain.ensure_income_transaction(transaction.kind)
    sharing_domain.ensure_matches_group_currency(transaction.currency, group.currency)
    sharing_domain.ensure_income_not_after_leave(actor.leaves_on, transaction.booked_on)

    allocation = sharing_repo.find_income_allocation(db, group.id, transaction.id)
    if allocation is not None:
        _ensure_allocation_unlocked(db, allocation)
    open_periods = sharing_repo.list_open_periods(db, [group.id]).get(group.id, [])
    period = sharing_domain.pick_booking_period(open_periods, transaction.booked_on)
    period_id = period.id if period else None

    sharing_domain.ensure_allocation_within_income(
        amount=payload.amount,
        income_amount=sharing_domain.build_income_amount(transaction.postings),
        allocated_income_amounts=sharing_domain.build_income_amount_for_allocations(
            transaction.sharing_income_allocations),
        current_allocation_amount=allocation.amount if allocation else sharing_domain.ZERO)
    if allocation is None or allocation.amount != payload.amount or allocation.period_id != period_id:
        touched = [period_id] + ([allocation.period_id] if allocation is not None else [])
        sharing_repo.suspend_pending_closure(db, group.id, [pid for pid in touched if pid is not None])
    if allocation is None:
        allocation = sharing_repo.add_income_allocation(
            db, group_id=group.id, member_id=actor.id, transaction_id=transaction.id,
            amount=payload.amount, period_id=period_id,
        )
    else:
        sharing_domain.ensure_allocation_owner(allocation.member_id, actor.id)
        allocation.amount = payload.amount
        allocation.period_id = period_id

    db.commit()
    return serialize_income_allocation(allocation)


def delete_income_allocation(
        db: Session, *, user_id: int, group_public_id: UUID, transaction_public_id: UUID,
) -> None:
    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = _find_membership(group, user_id)
    sharing_domain.ensure_can_allocate_income(actor.status, archived=group.archived_at is not None)

    transaction = transaction_repo.get_accessible_transaction(db, user_id, transaction_public_id)
    allocation = sharing_repo.find_income_allocation(db, group.id, transaction.id)
    if allocation is None or allocation.member_id != actor.id:
        raise NotFoundError("Income allocation not found")

    _ensure_allocation_unlocked(db, allocation)
    if allocation.period_id is not None:
        sharing_repo.suspend_pending_closure(db, group.id, [allocation.period_id])
    db.delete(allocation)
    db.commit()


def _get_group_for_transaction_links(
        db: Session, user_id: int, group_public_id: UUID,
) -> tuple[SharingGroup, SharingGroupMember]:
    """The locked group and the caller's membership, once the caller is allowed to link transactions."""
    group = sharing_repo.get_accessible_sharing_groups(db, user_id, [group_public_id], for_update=True)[group_public_id]
    actor = _find_membership(group, user_id)
    sharing_domain.ensure_can_manage_shared_transactions(actor.status, archived=group.archived_at is not None)
    return group, actor


def link_transactions_to_group(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        payload: SharingTransactionsWrite,
) -> SharingTransactionsChangedOut:
    """
    Books existing expenses of the caller in the group, as at creation: each goes to the open period of
    its date or wait for one, and the caller is the payer. All or nothing; what is already in the group is left alone.
    """
    group, actor = _get_group_for_transaction_links(db, user_id, group_public_id)
    transactions = transaction_repo.get_accessible_transactions(
        db, user_id, payload.transaction_public_ids, for_update=True,
    )
    open_periods = sharing_repo.list_open_periods(db, [group.id]).get(group.id, [])
    members_by_user_id = {member.user_id: member for member in group.members}

    plan = []
    for transaction in transactions:
        sharing_domain.ensure_shareable_transaction(transaction.kind)
        sharing_domain.ensure_matches_group_currency(transaction.currency, group.currency)
        sharing_domain.ensure_not_shared_elsewhere(transaction.sharing_group_id, group.id)
        if transaction.sharing_group_id == group.id:
            continue
        for posting in transaction.postings:
            if posting.account is not None:
                sharing_domain.ensure_account_holders_take_part(
                    [holder.user_id for holder in posting.account.holders], members_by_user_id, transaction.booked_on)
        period = sharing_domain.pick_booking_period(open_periods, transaction.booked_on)
        terms = period.terms if period else sharing_domain.pick_current_terms(group.terms, transaction.booked_on)
        sharing_domain.ensure_payer_has_share(actor.id, [share.member_id for share in terms.shares])
        plan.append((transaction, period))

    sharing_repo.suspend_pending_closure(db, group.id, [period.id for _, period in plan if period is not None])
    for transaction, period in plan:  # nothing is written before every transaction passed
        transaction.sharing_group_id = group.id
        transaction.sharing_period_id = period.id if period else None  # None: waits for the period covering its date
        for posting in transaction.postings:
            if posting.account_id is not None:
                posting.attributed_to_id = user_id

    changed = [transaction.public_id for transaction, _ in plan]  # read before the commit expires the objects
    db.commit()
    return SharingTransactionsChangedOut(transaction_public_ids=changed)


def unlink_transactions_from_group(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        payload: SharingTransactionsWrite,
) -> SharingTransactionsChangedOut:
    """Takes expenses out of the group, payer included. Refused once their period is closed."""
    group, _ = _get_group_for_transaction_links(db, user_id, group_public_id)
    transactions = transaction_repo.get_accessible_transactions(
        db, user_id, payload.transaction_public_ids, for_update=True,
    )
    statuses = sharing_repo.load_period_statuses(
        db, {transaction.sharing_period_id for transaction in transactions if transaction.sharing_period_id is not None}
    )

    to_unlink = []
    for transaction in transactions:
        sharing_domain.ensure_not_shared_elsewhere(transaction.sharing_group_id, group.id)
        if transaction.sharing_group_id is None:
            continue
        if transaction.sharing_period_id is not None:
            sharing_domain.ensure_sharing_period_open(statuses[transaction.sharing_period_id])
        to_unlink.append(transaction)

    sharing_repo.suspend_pending_closure(
        db, group.id, [t.sharing_period_id for t in to_unlink if t.sharing_period_id is not None])
    for transaction in to_unlink:
        transaction.sharing_group_id = None
        transaction.sharing_period_id = None
        for posting in transaction.postings:
            if posting.account_id is not None:
                posting.attributed_to_id = None

    changed = [transaction.public_id for transaction in to_unlink]
    db.commit()
    return SharingTransactionsChangedOut(transaction_public_ids=changed)


def _cover_new_member(db: Session, group: SharingGroup, member: SharingGroupMember, now: datetime, today: date) -> None:
    """
    Gives the member that just became active a share in the rules: Gives the member that just became active a share in
    the rules: from the first day of the open period (new rules derived from those in force, which closed periods keep
    using, followed by the later periods that followed them too) and in the accepted rules no period uses yet.
    """
    latest = _require_current_period(db, group.id, today)
    open_periods = sharing_repo.list_open_periods(db, [group.id]).get(group.id, [])
    active_ids = [other.id for other in group.members if other.status is SharingMemberStatus.ACTIVE]
    payers_by_period = _payer_member_ids_by_period(db, group, open_periods)

    sharing_domain.cancel_outdated_pending_terms(group.terms, open_periods, active_ids, payers_by_period, today, now)

    for terms in sharing_domain.pick_unused_accepted_terms(group.terms, latest):
        if not sharing_domain.covers_member(terms, member.id):
            terms.shares.append(sharing_domain.build_member_share(terms.split_mode, member.id))

    in_force = latest.terms
    if latest.status is not SharingPeriodStatus.OPEN or sharing_domain.covers_member(in_force, member.id):
        return

    shares = sharing_domain.build_shares_with_member(in_force.shares, in_force.split_mode, member.id)
    sharing_domain.supersede_accepted_terms(group.terms, latest.starts_on)
    db.flush()  # free the unique (group, effective_from) slot before the derived rules take it
    derived = sharing_repo.add_sharing_terms(
        db,
        group_id=group.id,
        proposer_member_id=member.id,
        split_mode=in_force.split_mode,
        zero_income_policy=in_force.zero_income_policy,
        effective_from=latest.starts_on,
        shares=shares,
        status=SharingTermsStatus.ACCEPTED,
        decided_at=now,
    )
    latest.terms = derived  # the derived rules start with the open period: they govern it from now on
    sharing_domain.rebase_following_periods(open_periods, in_force, derived, after=latest.starts_on)


def _terms_for_period_start(group: SharingGroup, starts_on: date) -> SharingTerms:
    """The group rules a period starting on `starts_on` follows: those in force on that day."""
    terms = sharing_domain.pick_current_terms(group.terms, starts_on)
    if terms is None:
        raise RuntimeError("A sharing group always has rules in force")
    return terms


def _create_missing_periods(db: Session, group: SharingGroup, today: date) -> list[SharingPeriod]:
    """
    The months up to today without a period (after the latest one, or left by a deleted period), each with the rules
    in force on its first day.
    """
    bounds = sharing_domain.build_missing_periods(sharing_repo.list_period_starts(db, group.id), today)
    return [
        sharing_repo.add_sharing_period(
            db, group_id=group.id, terms_id=_terms_for_period_start(group, period.starts_on).id,
            starts_on=period.starts_on, ends_on=period.ends_on,
        )
        for period in bounds
    ]


def _attach_waiting_transactions(db: Session, group: SharingGroup) -> None:
    sharing_repo.attach_orphan_transactions(db, group.id)
    sharing_repo.attach_orphan_income_allocations(db, group.id)


def sync_sharing_periods(db: Session, *, group_id: int, today: date) -> SharingPeriodSyncOut:
    """
    Scheduled job, one group: creates the missing periods and attaches what waited for them. Never closes
    nor settles anything. No user: the job is the actor.
    """
    group = sharing_repo.find_sharing_group_for_update(db, group_id)
    if group is None or group.archived_at is not None:
        return SharingPeriodSyncOut(created=0)

    created = _create_missing_periods(db, group, today)
    _attach_waiting_transactions(db, group)

    db.commit()
    return SharingPeriodSyncOut(created=len(created))


def create_future_periods(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        payload: SharingPeriodsWrite,
        today: date | None = None,
) -> SharingGroupOut:
    """Creates `count` periods after the latest one, in one click. Catches up first."""
    today = today or date.today()

    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = _find_membership(group, user_id)
    sharing_domain.ensure_can_manage_periods(actor.status, archived=group.archived_at is not None)

    _create_missing_periods(db, group, today)
    latest = sharing_repo.find_latest_sharing_period(db, group.id)
    for bounds in sharing_domain.build_future_periods(latest.ends_on, payload.count):
        sharing_repo.add_sharing_period(
            db, group_id=group.id, terms_id=_terms_for_period_start(group, bounds.starts_on).id,
            starts_on=bounds.starts_on, ends_on=bounds.ends_on,
        )
    _attach_waiting_transactions(db, group)

    db.commit()
    return get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def delete_future_period(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        period_public_id: UUID,
        today: date | None = None,
) -> SharingGroupOut:
    """Deletes a period that has not started. What it held stays in the group and waits for a period."""
    today = today or date.today()

    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = _find_membership(group, user_id)
    sharing_domain.ensure_can_manage_periods(actor.status, archived=group.archived_at is not None)

    period = sharing_repo.find_group_period(db, group.id, period_public_id)
    if period is None:
        raise NotFoundError("Sharing period not found")
    sharing_domain.ensure_period_deletable(period, today)

    sharing_repo.delete_sharing_periods(db, [period.id])
    db.expunge(period)
    db.commit()
    return get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def request_group_leave(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        payload: SharingLeaveWrite,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    """
    The caller leaves after the current month: he stays an active member, with every right, until the closure that
    covers it, but the periods that follow already run without him. The creator hands the group over right away.
    """
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = _find_membership(group, user_id)
    leaves_on = sharing_domain.build_leaves_on(today)
    staying = [
        member for member in group.members
        if member.status is SharingMemberStatus.ACTIVE and member.id != actor.id and member.leaves_on is None
    ]
    sharing_domain.ensure_can_request_leave(
        actor.status, leaves_on=actor.leaves_on, staying_count=len(staying), archived=group.archived_at is not None,
    )

    successor_public_id = payload.successor_user_public_id
    successor = next((member for member in group.members if member.user.public_id == successor_public_id), None)
    sharing_domain.ensure_valid_successor(
        actor=actor, actor_is_creator=group.created_by_id == user_id,
        requested=successor_public_id is not None, successor=successor,
    )

    expense_ids, income_ids = sharing_repo.list_leave_blockers(db, group_id=group.id, member=actor, leaves_on=leaves_on)
    sharing_domain.ensure_nothing_blocks_leave(expense_ids, income_ids)

    pending = sharing_domain.pick_pending_terms(group.terms)
    if pending is not None:  # accepted, it would put the member back in periods he has left
        pending.status = SharingTermsStatus.CANCELLED
        pending.decided_at = now

    _release_member_from_rules(db, group, actor, leaves_on, today, now)
    actor.leaves_on = leaves_on
    if successor is not None:
        group.created_by_id = successor.user_id
    db.commit()
    return get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def cancel_group_leave(
        db: Session, *, user_id: int, group_public_id: UUID, today: date | None = None,
) -> SharingGroupOut:
    """Until the end of the month: the member comes back in the rules of the periods that follow, with a neutral share."""
    today = today or date.today()

    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = _find_membership(group, user_id)
    sharing_domain.ensure_can_cancel_leave(actor.leaves_on, today=today, archived=group.archived_at is not None)

    latest = _require_current_period(db, group.id, today)
    for terms in sharing_domain.pick_unused_accepted_terms(group.terms, latest):
        if not sharing_domain.covers_member(terms, actor.id):
            terms.shares.append(sharing_domain.build_member_share(terms.split_mode, actor.id))
    actor.leaves_on = None
    db.commit()
    return get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def _release_member_from_rules(
        db: Session, group: SharingGroup, member: SharingGroupMember, leaves_on: date, today: date, now: datetime,
) -> None:
    """
    Takes the member out of the rules from the day after `leaves_on`: the accepted rules no period uses yet lose his
    share in place, and the rules the periods after the leave follow are replaced by new ones derived without him
    (rules a period uses are never edited).
    """
    latest = _require_current_period(db, group.id, today)
    for terms in sharing_domain.pick_unused_accepted_terms(group.terms, latest):
        sharing_domain.remove_member_share(terms, member.id)

    starts_on = sharing_domain.build_start_after_leave(leaves_on)
    base = sharing_domain.pick_current_terms(group.terms, starts_on)
    if base is None or base.effective_from > leaves_on or not sharing_domain.covers_member(base, member.id):
        return  # nothing follows these rules, or the rules starting then were just changed in place

    open_periods = sharing_repo.list_open_periods(db, [group.id]).get(group.id, [])
    derived = sharing_repo.add_sharing_terms(
        db,
        group_id=group.id,
        proposer_member_id=member.id,
        split_mode=base.split_mode,
        zero_income_policy=base.zero_income_policy,
        effective_from=starts_on,
        shares=sharing_domain.build_shares_without_member(base.shares, base.split_mode, member.id),
        status=SharingTermsStatus.ACCEPTED,
        decided_at=now,
    )
    sharing_domain.rebase_following_periods(open_periods, base, derived, after=leaves_on)
