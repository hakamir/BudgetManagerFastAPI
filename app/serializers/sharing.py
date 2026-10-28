from collections.abc import Sequence, Mapping
from datetime import date
from decimal import Decimal
from typing import Iterable
from uuid import UUID

from app.models import SharingGroup, SharingGroupMember, SharingTerms, SharingPeriod, SharingPeriodStatus, \
    SharingIncomeAllocation, SharingClosure, SharingClosureStatus, SharingSettlement
from app.schemas.sharing import SharingGroupOut, SharingMemberOut, SharingTermsOut, SharingTermsVoteOut, \
    SharingTermsShareOut, SharingPeriodOut, SharingBalanceOut, SharingIncomeAllocationOut, SharingClosureOut, \
    SharingClosureConfirmationOut, SharingClosureResidualOut, SharingSuggestedTransferOut, SharingTransferOut, \
    SharingIncomeAllocationsOut

import app.domain.sharing as sharing_domain
from app.domain.sharing import BalanceLine
from app.serializers.accounts import serialize_account_item


def serialize_sharing_member(member: SharingGroupMember, current_user_id: int) -> SharingMemberOut:
    profile = member.user.profile

    return SharingMemberOut(
        user_public_id=member.user.public_id,
        first_name=profile.firstname if profile else None,
        last_name=profile.lastname if profile else None,
        avatar_url=profile.avatar_url if profile else None,
        status=member.status,
        joined_at=member.joined_at,
        left_at=member.left_at,
        leaves_on=member.leaves_on,
        is_me=member.user_id == current_user_id,
    )


def serialize_sharing_members(members: Iterable[SharingGroupMember], current_user_id: int) -> list[SharingMemberOut]:
    return [
        serialize_sharing_member(member, current_user_id)
        for member in members
    ]


def serialize_sharing_terms(terms: SharingTerms | None) -> SharingTermsOut | None:
    if terms is None:
        return None

    return SharingTermsOut(
        public_id=terms.public_id,
        status=terms.status,
        split_mode=terms.split_mode,
        zero_income_policy=terms.zero_income_policy,
        effective_from=terms.effective_from,
        proposed_by_public_id=terms.proposed_by.user.public_id,
        created_at=terms.created_at,
        decided_at=terms.decided_at,
        shares=[
            SharingTermsShareOut(
                user_public_id=share.member.user.public_id,
                weight=share.weight
            )
            for share in terms.shares
        ],
        votes=[
            SharingTermsVoteOut(
                user_public_id=vote.member.user.public_id,
                approved=vote.approved,
                voted_at=vote.voted_at,
            )
            for vote in terms.votes
        ],
    )


def serialize_sharing_period(
        period: SharingPeriod | None,
        terms: SharingTerms | None,
        paid_by_member: dict[int, Decimal],
        income_by_member: Mapping[int, Decimal],
        member_public_ids: dict[int, UUID],
        carried_in: Mapping[int, Decimal] | None = None,
        closure_public_id: UUID | None = None,
) -> SharingPeriodOut | None:
    if period is None or terms is None:
        return None

    if period.status == SharingPeriodStatus.OPEN:
        lines = list(sharing_domain.build_live_lines(terms, paid_by_member, income_by_member, carried_in).values())
    else:
        # Frozen at closure: later changes of rules or incomes never move a closed period.
        lines = sharing_domain.build_snapshot_lines(period.balances)

    return SharingPeriodOut(
        public_id=period.public_id,
        status=period.status,
        starts_on=period.starts_on,
        ends_on=period.ends_on,
        closed_at=period.closed_at,
        balances=serialize_sharing_balances(lines, member_public_ids),
        prorata_unavailable=sharing_domain.is_prorata_unavailable(terms.split_mode, terms.shares, income_by_member),
        closure_public_id=closure_public_id,
    )


def _to_member_paid(
        group: SharingGroup, paid_by_user_id_by_period: Mapping[int, dict[int, Decimal]],
) -> dict[int, dict[int, Decimal]]:
    member_id_by_user_id = {member.user_id: member.id for member in group.members}
    return {
        period_id: {member_id_by_user_id[user_id]: amount for user_id, amount in paid_by_user.items()}
        for period_id, paid_by_user in paid_by_user_id_by_period.items()
    }


def _carried_in_of(periods: Sequence[SharingPeriod], period: SharingPeriod) -> dict[int, Decimal]:
    """What the closed period right before `period` carried out (nothing if that one is still open)."""
    previous = sharing_domain.pick_previous_period(periods, period)
    if previous is None or previous.status is SharingPeriodStatus.OPEN:
        return {}
    return sharing_domain.build_carried_in(previous.balances)


def _closure_residuals(
        closure: SharingClosure,
        lot: Sequence[SharingPeriod],
        periods: Sequence[SharingPeriod],
        paid_by_member_by_period: Mapping[int, dict[int, Decimal]],
        income_by_member_by_period: Mapping[int, dict[int, Decimal]],
) -> dict[int, Decimal]:
    """By member id: what is carried to the next period or waived. Live while in progress, frozen once completed."""
    if not lot:
        return {}

    if closure.status is SharingClosureStatus.COMPLETED:
        return {balance.member_id: balance.carried_out_amount + balance.waived_amount for balance in lot[-1].balances}

    if closure.status not in (SharingClosureStatus.PENDING, SharingClosureStatus.SUSPENDED):
        return {}

    period_lines = [
        sharing_domain.build_live_lines(
            period.terms, paid_by_member_by_period.get(period.id, {}), income_by_member_by_period.get(period.id, {}))
        for period in lot
    ]
    last = sharing_domain.build_closure_lines(
        period_lines, _carried_in_of(periods, lot[0]), sharing_domain.build_declared_transfers(closure.settlements),
        closure.remainder_policy)[-1]
    return {member_id: line.carried_out_amount + line.waived_amount for member_id, line in last.items()}


def serialize_sharing_transfer(
        settlement: SharingSettlement, member_public_ids: dict[int, UUID], viewer_member_id: int | None,
) -> SharingTransferOut:
    """Each member sees his own account of the transfer, never the other member's."""
    return SharingTransferOut(
        public_id=settlement.public_id,
        status=settlement.status,
        from_user_public_id=member_public_ids[settlement.from_member_id],
        to_user_public_id=member_public_ids[settlement.to_member_id],
        amount=settlement.amount,
        suggested_amount=settlement.suggested_amount,
        transferred_on=settlement.transferred_on,
        from_account=(
            serialize_account_item(settlement.from_account)
            if viewer_member_id == settlement.from_member_id else None
        ),
        to_account=(
            serialize_account_item(settlement.to_account)
            if settlement.to_account is not None and viewer_member_id == settlement.to_member_id else None
        ),
        transaction_public_id=settlement.transaction.public_id if settlement.transaction else None,
        created_at=settlement.created_at,
        confirmed_at=settlement.confirmed_at,
    )


def _unsettled_departure_member_ids(
        closure: SharingClosure,
        lot: Sequence[SharingPeriod],
        residuals: Mapping[int, Decimal],
        members: Iterable[SharingGroupMember],
) -> list[int]:
    """In progress: the departing members a carry cannot let go, the rule that keeps the closure from completing."""
    if not lot or closure.status not in (SharingClosureStatus.PENDING, SharingClosureStatus.SUSPENDED):
        return []
    departing = sharing_domain.pick_departing_members(members, max(period.ends_on for period in lot))
    return sharing_domain.list_unsettled_departures(
        residuals, [member.id for member in departing], closure.remainder_policy,
    )


def serialize_sharing_closure(
        closure: SharingClosure,
        periods: Sequence[SharingPeriod],
        paid_by_member_by_period: Mapping[int, dict[int, Decimal]],
        income_by_member_by_period: Mapping[int, dict[int, Decimal]],
        member_public_ids: dict[int, UUID],
        viewer_member_id: int | None = None,
        *,
        members: Iterable[SharingGroupMember],
) -> SharingClosureOut:
    lot = sorted((period for period in periods if period.closure_id == closure.id), key=lambda p: p.starts_on)
    residuals = _closure_residuals(closure, lot, periods, paid_by_member_by_period, income_by_member_by_period)
    in_progress = closure.status in (SharingClosureStatus.PENDING, SharingClosureStatus.SUSPENDED)
    suggested = sharing_domain.build_suggested_transfers(residuals) if in_progress else []

    return SharingClosureOut(
        public_id=closure.public_id,
        status=closure.status,
        remainder_policy=closure.remainder_policy,
        created_by_public_id=member_public_ids[closure.created_by_id],
        created_at=closure.created_at,
        decided_at=closure.decided_at,
        period_public_ids=[period.public_id for period in lot],
        confirmations=[
            SharingClosureConfirmationOut(
                user_public_id=member_public_ids[confirmation.member_id], confirmed_at=confirmation.confirmed_at)
            for confirmation in sorted(closure.confirmations, key=lambda c: (c.confirmed_at, c.id))
        ],
        residuals=[
            SharingClosureResidualOut(user_public_id=member_public_ids[member_id], amount=amount)
            for member_id, amount in sorted(residuals.items()) if amount != 0
        ],
        suggested_transfers=[
            SharingSuggestedTransferOut(
                from_user_public_id=member_public_ids[transfer.from_member_id],
                to_user_public_id=member_public_ids[transfer.to_member_id],
                amount=transfer.amount,
            )
            for transfer in suggested
        ],
        transfers=[
            serialize_sharing_transfer(settlement, member_public_ids, viewer_member_id)
            for settlement in sorted(closure.settlements, key=lambda settlement: settlement.id)
        ],
        unsettled_departure_user_public_ids=[
            member_public_ids[member_id]
            for member_id in _unsettled_departure_member_ids(closure, lot, residuals, members)
        ],
    )


def _viewer_member_id(group: SharingGroup, viewer_user_id: int) -> int | None:
    return next((member.id for member in group.members if member.user_id == viewer_user_id), None)


def serialize_sharing_closures(
        group: SharingGroup,
        closures: Sequence[SharingClosure],
        periods: Sequence[SharingPeriod],
        viewer_user_id: int,
        paid_by_user_id_by_period: Mapping[int, dict[int, Decimal]] | None = None,
        income_by_member_by_period: Mapping[int, dict[int, Decimal]] | None = None,
) -> list[SharingClosureOut]:
    member_public_ids = sharing_domain.build_member_public_ids(group)
    paid_by_member = _to_member_paid(group, paid_by_user_id_by_period or {})
    viewer_member_id = _viewer_member_id(group, viewer_user_id)
    return [
        serialize_sharing_closure(
            closure, periods, paid_by_member, income_by_member_by_period or {}, member_public_ids, viewer_member_id,
            members=group.members)
        for closure in closures
    ]


def serialize_sharing_group(
        group: SharingGroup,
        today: date,
        current_user_id: int,
        periods: Sequence[SharingPeriod] = (),
        closures: Sequence[SharingClosure] = (),
        paid_by_user_id_by_period: Mapping[int, dict[int, Decimal]] | None = None,
        income_by_member_by_period: Mapping[int, dict[int, Decimal]] | None = None,
) -> SharingGroupOut:
    current_terms = sharing_domain.pick_current_terms(group.terms, today)
    pending_terms = sharing_domain.pick_pending_terms(group.terms)
    member_public_ids = sharing_domain.build_member_public_ids(group)
    paid_by_member = _to_member_paid(group, paid_by_user_id_by_period or {})
    income_by_period = income_by_member_by_period or {}
    covering = sharing_domain.pick_period_covering(periods, today)
    closure_public_ids = {closure.id: closure.public_id for closure in closures}
    in_progress = next((closure for closure in closures if closure.status in (
        SharingClosureStatus.PENDING, SharingClosureStatus.SUSPENDED)), None)

    def serialize_period(period: SharingPeriod) -> SharingPeriodOut | None:
        # A period is read with its own rules, not with those in force today.
        return serialize_sharing_period(
            period=period,
            terms=period.terms,
            paid_by_member=paid_by_member.get(period.id, {}),
            income_by_member=income_by_period.get(period.id, {}),
            member_public_ids=member_public_ids,
            carried_in=_carried_in_of(periods, period),
            closure_public_id=closure_public_ids.get(period.closure_id),
        )

    return SharingGroupOut(
        public_id=group.public_id,
        name=group.name,
        currency=group.currency,
        created_by_public_id=(group.created_by.public_id if group.created_by else None),
        created_at=group.created_at,
        updated_at=group.updated_at,
        archived_at=group.archived_at,

        members=serialize_sharing_members(group.members, current_user_id),

        current_terms=serialize_sharing_terms(current_terms),
        pending_terms=serialize_sharing_terms(pending_terms),
        upcoming_terms=serialize_sharing_terms(sharing_domain.pick_upcoming_terms(group.terms, today)),

        current_period_public_id=covering.public_id if covering else None,
        periods=[serialize_period(period) for period in periods],
        closure=(
            serialize_sharing_closure(
                in_progress, periods, paid_by_member, income_by_period, member_public_ids,
                _viewer_member_id(group, current_user_id), members=group.members)
            if in_progress else None
        ),
    )


def serialize_sharing_balances(
        balances: Iterable[BalanceLine],
        member_public_ids: dict[int, UUID],
) -> list[SharingBalanceOut]:
    return [
        SharingBalanceOut(
            user_public_id=member_public_ids[balance.member_id],
            paid_amount=balance.paid_amount,
            due_amount=balance.due_amount,
            carried_in_amount=balance.carried_in_amount,
            settled_amount=balance.settled_amount,
            net_amount=balance.net_amount,
            carried_out_amount=balance.carried_out_amount,
            waived_amount=balance.waived_amount,
        ) for balance in balances
    ]


def serialize_income_allocation(allocation: SharingIncomeAllocation) -> SharingIncomeAllocationOut:
    transaction = allocation.transaction
    return SharingIncomeAllocationOut(
        transaction_public_id=transaction.public_id,
        user_public_id=allocation.member.user.public_id,
        label=transaction.label,
        booked_on=transaction.booked_on,
        income_amount=sharing_domain.build_income_amount(transaction.postings),
        amount=allocation.amount,
        created_at=allocation.created_at,
    )

def serialize_income_allocations(
        allocations: Iterable[SharingIncomeAllocation],
        total: int,
        limit: int,
        offset: int) -> SharingIncomeAllocationsOut:
    return SharingIncomeAllocationsOut(
        total=total,
        limit=limit,
        offset=offset,
        items=[serialize_income_allocation(allocation) for allocation in allocations],
    )