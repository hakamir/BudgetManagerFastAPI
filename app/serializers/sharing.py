from collections.abc import Sequence, Mapping
from datetime import date
from decimal import Decimal
from typing import Iterable
from uuid import UUID

from app.models import SharingGroup, SharingGroupMember, SharingTerms, SharingPeriod, SharingPeriodStatus, \
    SharingIncomeAllocation
from app.schemas.sharing import SharingGroupOut, SharingMemberOut, SharingTermsOut, SharingTermsVoteOut, \
    SharingTermsShareOut, SharingPeriodOut, SharingBalanceOut, SharingIncomeAllocationOut

import app.domain.sharing as sharing_domain
from app.domain.sharing import BalanceLine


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
        is_me=member.user_id == current_user_id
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
        period_unit=terms.period_unit,
        period_count=terms.period_count,
        zero_income_policy=terms.zero_income_policy,
        effective_from=terms.effective_from,
        proposed_by_public_id=terms.proposed_by.user.public_id,
        created_at=terms.created_at,
        decided_at=terms.decided_at,
        shares=[
            SharingTermsShareOut(
                user_public_id=share.member.user.public_id,
                declared_income=share.declared_income,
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
        member_public_ids: dict[int, UUID]
) -> SharingPeriodOut | None:
    if period is None or terms is None:
        return None

    weights = sharing_domain.build_split_weights(terms.split_mode, terms.shares, income_by_member)
    excluded = sharing_domain.build_excluded_member_ids(
        terms.split_mode, terms.zero_income_policy, terms.shares, income_by_member)

    if period.status == SharingPeriodStatus.OPEN:
        carried_in = {}
        settled_by_member = {}
    else:
        paid_by_member = {
            balance.member_id: balance.paid_amount for balance in period.balances
        }

        carried_in = {
            balance.member_id: balance.carried_in_amount for balance in period.balances
        }
        settled_by_member = {
            balance.member_id: balance.settled_amount for balance in period.balances
        }

    balances = sharing_domain.build_balance_lines(
        paid_by_member=paid_by_member,
        weights=weights,
        carried_in=carried_in,
        settled_by_member=settled_by_member,
        excluded=excluded,
    )

    return SharingPeriodOut(
        public_id=period.public_id,
        status=period.status,
        starts_on=period.starts_on,
        ends_on=period.ends_on,
        closed_at=period.closed_at,
        settled_at=period.settled_at,
        balances=serialize_sharing_balances(balances.values(), member_public_ids),
        prorata_unavailable=sharing_domain.is_prorata_unavailable(terms.split_mode, terms.shares, income_by_member),
        merged_count=period.merged_count,
    )


def serialize_sharing_group(
        group: SharingGroup,
        current_period: SharingPeriod | None,
        paid_by_user_id: dict[int, Decimal],
        today: date,
        current_user_id: int,
        open_periods: Sequence[SharingPeriod] = (),
        paid_by_user_id_by_period: Mapping[int, dict[int, Decimal]] | None = None,
        income_by_member_by_period: Mapping[int, dict[int, Decimal]] | None = None,
) -> SharingGroupOut:
    member_id_by_user_id = {member.user_id: member.id for member in group.members}

    def to_member_ids(paid_by_user: Mapping[int, Decimal]) -> dict[int, Decimal]:
        return {member_id_by_user_id[user_id]: amount for user_id, amount in paid_by_user.items()}

    current_terms = sharing_domain.pick_current_terms(group.terms, today)
    pending_terms = sharing_domain.pick_pending_terms(group.terms)
    member_public_ids = sharing_domain.build_member_public_ids(group)
    paid_by_period = paid_by_user_id_by_period or {}
    income_by_period = income_by_member_by_period or {}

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

        # A period is read with its own rules, not with those in force today.
        current_period=serialize_sharing_period(
            period=current_period,
            terms=current_period.terms if current_period else None,
            paid_by_member=to_member_ids(paid_by_user_id),
            income_by_member=income_by_period.get(current_period.id, {}) if current_period else {},
            member_public_ids=member_public_ids,
        ),
        open_periods=[
            serialize_sharing_period(
                period=period,
                terms=period.terms,
                paid_by_member=to_member_ids(paid_by_period.get(period.id, {})),
                income_by_member=income_by_period.get(period.id, {}),
                member_public_ids=member_public_ids,
            )
            for period in open_periods
        ],
        merge_planned_on=sharing_domain.build_merge_planned_on(open_periods, today),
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
        ) for balance in balances
    ]


def serialize_income_allocation(allocation: SharingIncomeAllocation) -> SharingIncomeAllocationOut:
    transaction = allocation.transaction
    return SharingIncomeAllocationOut(
        transaction_public_id=transaction.public_id,
        label=transaction.label,
        booked_on=transaction.booked_on,
        income_amount=sharing_domain.build_income_amount(transaction.postings),
        amount=allocation.amount,
        created_at=allocation.created_at,
    )
