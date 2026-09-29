from collections.abc import Sequence
from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.schemas.sharing import SharingGroupOut, SharingGroupWrite, SharingInviteWrite, SharingInvitationRespond, \
    SharingInvitationResponse
import app.repositories.sharing as sharing_repo
from app.serializers.sharing import serialize_sharing_group
from app.models import SharingMemberStatus, SharingGroup, SharingPeriodUnit, SharingGroupMember
from app.domain.sharing import build_first_period, ensure_can_invite_members, ensure_can_be_invited, \
    ensure_can_respond_to_invitation
from app.domain.errors import NotFoundError
import app.repositories.users as user_repo


def list_sharing_groups(
        db: Session,
        user_id: int,
        today: date | None = None
) -> list[SharingGroupOut]:
    today = today or date.today()

    groups = sharing_repo.list_accessible_sharing_groups(db, user_id)

    if not groups:
        return []

    current_periods = sharing_repo.load_current_periods(db, [group.id for group in groups], today)

    paid_totals = sharing_repo.load_paid_totals(db, [period.id for period in current_periods.values()])

    return [serialize_sharing_group(
        group=group,
        current_period=current_periods.get(group.id),
        paid_by_user_id=paid_totals.get(current_periods[group.id].id, {}) if group.id in current_periods else {},
        today=today,
        current_user_id=user_id,
    ) for group in groups]


def _serialize_groups(
        db: Session,
        user_id: int,
        groups: Sequence[SharingGroup],
        today: date
) -> list[SharingGroupOut]:
    current_periods = sharing_repo.load_current_periods(db, [group.id for group in groups], today)
    paid_totals = sharing_repo.load_paid_totals(db, [period.id for period in current_periods.values()])

    result = []
    for group in groups:
        period = current_periods.get(group.id)
        result.append(serialize_sharing_group(
            group=group,
            current_period=period,
            paid_by_user_id=paid_totals.get(period.id, {}) if period else {},
            today=today,
            current_user_id=user_id,
        ))
    return result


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
    bounds = build_first_period(today, SharingPeriodUnit.MONTH, 1)
    terms = sharing_repo.add_initial_terms(
        db, group_id=group.id, member_id=member.id, effective_from=bounds.starts_on, now=now
    )
    sharing_repo.add_sharing_period(
        db, group_id=group.id, terms_id=terms.id, starts_on=bounds.starts_on, ends_on=bounds.ends_on
    )

    db.commit()

    return get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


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
    ensure_can_invite_members(actor.status, archived=group.archived_at is not None)

    invitee = user_repo.find_user_by_email(db, payload.email)
    if invitee is None or not invitee.is_active:
        raise NotFoundError("User not found")

    existing = _find_membership(group, invitee.id)
    ensure_can_be_invited(existing.status if existing else None)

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
        payload: SharingInvitationResponse,
        now: datetime | None = None,
) -> SharingInvitationRespond:
    now = now or datetime.now(timezone.utc)

    group = sharing_repo.get_sharing_group_for_member(db, user_id, group_public_id)

    actor = _find_membership(group, user_id)
    ensure_can_respond_to_invitation(actor.status, archived=group.archived_at is not None)

    if payload.response == "accept":
        actor.status = SharingMemberStatus.ACTIVE
        actor.joined_at = now
        actor.left_at = None
    elif payload.response == "decline":
        actor.status = SharingMemberStatus.LEFT
        actor.joined_at = None
        actor.left_at = now
    db.commit()
    return SharingInvitationRespond(status=actor.status, joined_at=actor.joined_at, left_at=actor.left_at)
