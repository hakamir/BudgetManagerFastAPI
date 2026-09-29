from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from app.models import SharingGroup, SharingPeriod, SharingGroupMember, User, SharingTerms, SharingTermsShare, \
    SharingTermsVote, SharingPeriodBalance, Transaction, Posting
from app.repositories.access import can_access_sharing_group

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
            Transaction.sharing_period_id,
            Posting.attributed_to_id,
            func.coalesce(-func.sum(Posting.amount), Decimal("0")),
        )
    .join(Posting, Posting.transaction_id == Transaction.id)
    .where(
        Transaction.sharing_period_id.in_(period_ids),
        Posting.attributed_to_id.is_not(None),
    )
    .group_by(
            Transaction.sharing_period_id.in_(period_ids),
            Posting.attributed_to_id.is_not(None),
        )
    ).all()

    totals = defaultdict(dict)

    for period_id, member_id, amount in rows:
        totals[period_id][member_id] = amount

    return dict(totals)
