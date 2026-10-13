from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

import app.domain.sharing as sharing_domain
import app.repositories.sharing as sharing_repo
from app.domain.errors import ConflictError, NotFoundError
from app.models import (
    SharingClosure, SharingClosureConfirmation, SharingClosureStatus, SharingGroup, SharingMemberStatus,
    SharingPeriodBalance, SharingPeriodStatus,
)
from app.schemas.sharing import SharingClosureOut, SharingClosureWrite, SharingGroupOut
from app.serializers.sharing import serialize_sharing_closures
from app.services import sharing as sharing_service


def create_closure(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        payload: SharingClosureWrite,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    """
    Claims the oldest past periods of the group to close them together. The closure completes once every active
    member confirmed: the creator confirms by creating it, so a group of one is closed at once.
    """
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = sharing_service._find_membership(group, user_id)
    sharing_domain.ensure_can_manage_closures(actor.status, archived=group.archived_at is not None)

    if sharing_repo.find_active_closure(db, group.id) is not None:
        raise ConflictError("A closure is already in progress")

    periods = sharing_repo.list_periods(db, [group.id]).get(group.id, [])
    period_by_public_id = {period.public_id: period for period in periods}
    if any(public_id not in period_by_public_id for public_id in payload.period_public_ids):
        raise NotFoundError("Sharing period not found")

    covered = sharing_domain.pick_closure_periods(
        [period for period in periods if period.status is SharingPeriodStatus.OPEN],
        {period_by_public_id[public_id].id for public_id in payload.period_public_ids},
        today,
    )

    closure = sharing_repo.add_closure(
        db, group_id=group.id, created_by_id=actor.id, remainder_policy=payload.remainder_policy)
    for period in covered:
        period.closure_id = closure.id
    closure.confirmations.append(SharingClosureConfirmation(member_id=actor.id, confirmed_at=now))
    db.flush()

    _complete_if_ready(db, group, closure, today, now)

    db.commit()
    return sharing_service.get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def confirm_closure(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        closure_public_id: UUID,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = sharing_service._find_membership(group, user_id)
    sharing_domain.ensure_can_manage_closures(actor.status, archived=group.archived_at is not None)

    closure = _require_closure(db, group, closure_public_id)
    sharing_domain.ensure_closure_confirmable(closure.status)

    if all(confirmation.member_id != actor.id for confirmation in closure.confirmations):
        closure.confirmations.append(SharingClosureConfirmation(member_id=actor.id, confirmed_at=now))
        db.flush()

    _complete_if_ready(db, group, closure, today, now)

    db.commit()
    return sharing_service.get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def cancel_closure(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        closure_public_id: UUID,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    """Any active member can withdraw a closure that is not decided yet. Its periods are free again."""
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = sharing_service._find_membership(group, user_id)
    sharing_domain.ensure_can_manage_closures(actor.status, archived=group.archived_at is not None)

    closure = _require_closure(db, group, closure_public_id)
    sharing_domain.ensure_closure_cancellable(closure.status)

    closure.status = SharingClosureStatus.CANCELLED
    closure.decided_at = now
    sharing_repo.release_closure_periods(db, closure.id)

    db.commit()
    return sharing_service.get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def list_closures(
        db: Session, *, user_id: int, group_public_id: UUID, today: date | None = None,
) -> list[SharingClosureOut]:
    """Every closure of the group, the most recent first: in progress, completed and cancelled."""
    today = today or date.today()

    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id)
    periods = sharing_repo.list_periods(db, [group.id]).get(group.id, [])
    closures = sharing_repo.list_closures(db, [group.id]).get(group.id, [])

    period_ids = [period.id for period in periods]
    return serialize_sharing_closures(
        group, list(reversed(closures)), periods,
        paid_by_user_id_by_period=sharing_repo.load_paid_totals(db, period_ids),
        income_by_member_by_period=sharing_repo.load_income_totals(db, period_ids),
    )


def _require_closure(db: Session, group: SharingGroup, closure_public_id: UUID) -> SharingClosure:
    closure = sharing_repo.find_group_closure(db, group.id, closure_public_id)
    if closure is None:
        raise NotFoundError("Sharing closure not found")
    return closure


def _complete_if_ready(db: Session, group: SharingGroup, closure: SharingClosure, today: date, now: datetime) -> bool:
    active_ids = [member.id for member in group.members if member.status is SharingMemberStatus.ACTIVE]
    ready = sharing_domain.is_closure_ready(
        active_ids,
        [confirmation.member_id for confirmation in closure.confirmations],
        [settlement.status for settlement in closure.settlements],
    )
    if ready:
        _complete_closure(db, group, closure, active_ids, today, now)
    return ready


def _complete_closure(
        db: Session, group: SharingGroup, closure: SharingClosure, active_ids: list[int], today: date, now: datetime,
) -> None:
    """
    Freezes the periods of the closure. The group is locked: nothing moves while the balances are read.
    A period covering today exists before anything is closed, so the carry has a period to go to and the
    expenses still have an open one to land in.
    """
    sharing_service._create_missing_periods(db, group, today)
    sharing_service._attach_waiting_transactions(db, group)

    periods = sharing_repo.list_periods(db, [group.id])[group.id]
    lot = sorted((period for period in periods if period.closure_id == closure.id), key=lambda p: p.starts_on)

    # Still the oldest open periods, without a gap, and over: the closure may have waited for its confirmations.
    sharing_domain.pick_closure_periods(
        [period for period in periods if period.status is SharingPeriodStatus.OPEN],
        {period.id for period in lot}, today,
    )

    member_id_by_user_id = {member.user_id: member.id for member in group.members}
    period_ids = [period.id for period in lot]
    paid = sharing_repo.load_paid_totals(db, period_ids)
    incomes = sharing_repo.load_income_totals(db, period_ids)
    period_lines = [
        sharing_domain.build_live_lines(
            period.terms,
            {member_id_by_user_id[user_id]: amount for user_id, amount in paid.get(period.id, {}).items()},
            incomes.get(period.id, {}),
        )
        for period in lot
    ]

    previous = sharing_domain.pick_previous_period(periods, lot[0])
    carried_in = (
        sharing_domain.build_carried_in(previous.balances)
        if previous is not None and previous.status is not SharingPeriodStatus.OPEN else {}
    )

    closed_lines = sharing_domain.build_closure_lines(period_lines, carried_in, [], closure.remainder_policy)
    for period, lines in zip(lot, closed_lines):
        for line in lines.values():
            db.add(SharingPeriodBalance(
                period_id=period.id,
                member_id=line.member_id,
                paid_amount=line.paid_amount,
                due_amount=line.due_amount,
                carried_in_amount=line.carried_in_amount,
                settled_amount=line.settled_amount,
                carried_out_amount=line.carried_out_amount,
                waived_amount=line.waived_amount,
            ))
        period.status = SharingPeriodStatus.CLOSED
        period.closed_at = now

    closure.status = SharingClosureStatus.COMPLETED
    closure.decided_at = now
    db.flush()

    # Rules still waiting for a vote may aim at a period that is closed now.
    still_open = [period for period in periods if period.status is SharingPeriodStatus.OPEN]
    payers = sharing_service._payer_member_ids_by_period(db, group, still_open)
    sharing_domain.cancel_outdated_pending_terms(group.terms, still_open, active_ids, payers, today, now)
