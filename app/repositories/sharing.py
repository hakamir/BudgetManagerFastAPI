from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from app.models import SharingGroup, SharingPeriod, SharingGroupMember, User, SharingTerms, SharingTermsShare, \
    SharingTermsVote, SharingPeriodBalance, Transaction, Posting, SharingMemberStatus, SharingTermsStatus, \
    SharingSplitMode, SharingPeriodUnit
from app.repositories.access import can_access_sharing_group
from app.domain.errors import NotFoundError

"""Load members, -> user -> profile and terms -> settlement and votes"""
SHARING_GROUPS_DISPLAY_OPTIONS: tuple[ORMOption, ...] = (
    selectinload(SharingGroup.members)
    .selectinload(SharingGroupMember.user)
    .selectinload(User.profile),

    selectinload(SharingGroup.terms)
    .selectinload(SharingTerms.shares)
    .selectinload(SharingTermsShare.member)
    .selectinload(SharingGroupMember.user),

    selectinload(SharingGroup.terms)
    .selectinload(SharingTerms.votes)
    .selectinload(SharingTermsVote.member)
    .selectinload(SharingGroupMember.user),

    selectinload(SharingGroup.periods)
    .selectinload(SharingPeriod.balances)
    .selectinload(SharingPeriodBalance.member)
    .selectinload(SharingGroupMember.user),

    selectinload(SharingGroup.periods)
    .selectinload(SharingPeriod.terms),
)


def list_accessible_sharing_groups(db: Session, user_id: int) -> Sequence[SharingGroup]:
    return db.scalars(
        select(SharingGroup)
        .where(can_access_sharing_group(user_id))
        .options(*SHARING_GROUPS_DISPLAY_OPTIONS)
        .order_by(SharingGroup.updated_at.desc())
    ).all()


def load_current_periods(
        db: Session,
        group_ids: Sequence[int],
        today: date
) -> dict[int, SharingPeriod]:
    if not group_ids:
        return {}

    periods = db.scalars(
        select(SharingPeriod)
        .where(
            SharingPeriod.group_id.in_(group_ids),
            SharingPeriod.starts_on <= today,
            SharingPeriod.ends_on >= today,
        )
        .options(
            selectinload(SharingPeriod.balances),
            selectinload(SharingPeriod.terms),
        )
    ).all()

    return {
        period.group_id: period for period in periods
    }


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


def add_sharing_group_member(
        db: Session,
        *,
        group_id: int,
        user_id: int,
        status: SharingMemberStatus = SharingMemberStatus.INVITED,
        joined_at: datetime | None = None,
        invited_by_id: int | None = None,
) -> SharingGroupMember:
    member = SharingGroupMember(group_id=group_id, user_id=user_id, status=status, joined_at=joined_at, invited_by_id=invited_by_id)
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
    """Default rules of a new group: equal split, monthly periods, accepted by its only member"""
    terms = SharingTerms(
        group_id=group_id,
        status=SharingTermsStatus.ACCEPTED,
        split_mode=SharingSplitMode.EQUAL,
        period_unit=SharingPeriodUnit.MONTH,
        period_count=1,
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


def get_accessible_sharing_group(db: Session, user_id: int, public_id: UUID) -> SharingGroup:
    group = db.scalar(
        select(SharingGroup)
        .where(SharingGroup.public_id == public_id, can_access_sharing_group(user_id))
        .options(*SHARING_GROUPS_DISPLAY_OPTIONS)
        .execution_options(populate_existing=True)
    )
    if group is None:
        raise NotFoundError("Sharing group not found")
    return group


def get_sharing_group_for_member(db: Session, user_id: int, public_id: UUID) ->SharingGroup:
    group = db.scalar(
        select(SharingGroup)
        .join(SharingGroupMember)
        .where(
            SharingGroup.public_id == public_id,
            SharingGroupMember.user_id == user_id,
            SharingGroupMember.status.in_(
                (
                    SharingMemberStatus.INVITED,
                    SharingMemberStatus.ACTIVE,
                )
            ),
        )
        .options(*SHARING_GROUPS_DISPLAY_OPTIONS)
        .execution_options(populate_existing=True)
    )

    if group is None:
        raise NotFoundError("Sharing group not found")
    return group
