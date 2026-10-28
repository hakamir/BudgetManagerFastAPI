from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

import app.domain.sharing as sharing_domain
import app.repositories.accounts as accounts_repo
import app.repositories.sharing as sharing_repo
from app.domain.errors import ConflictError, NotFoundError
from app.domain.ledger import transfer_amounts
from app.models import (
    Posting, SharingClosure, SharingClosureConfirmation, SharingClosureStatus, SharingGroup, SharingGroupMember,
    SharingMemberStatus, SharingPeriod, SharingPeriodBalance, SharingPeriodStatus, SharingSettlement,
    SharingSettlementStatus, Transaction, TransactionKind,
)
from app.schemas.sharing import (
    SharingClosureOut, SharingClosureWrite, SharingGroupOut, SharingTransferAcceptWrite, SharingTransferWrite,
)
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
    Claims the oldest past periods of the group to close them together, with the transfers the creator made. The
    closure completes once every active member confirmed: the creator confirms by creating it, so a group of one is
    closed at once.
    """
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = sharing_service._find_membership(group, user_id)
    sharing_domain.ensure_can_manage_closures(actor.status, archived=group.archived_at is not None)

    if sharing_repo.find_active_closure(db, group.id) is not None:
        raise ConflictError("A closure is already in progress")

    # A month still missing would hide a gap from the "oldest first, without a gap" rule: create it first.
    sharing_service._create_missing_periods(db, group, today)
    sharing_service._attach_waiting_transactions(db, group)

    periods =sharing_repo.list_periods(db, [group.id]).get(group.id, [])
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
    db.flush()

    for transfer in payload.transfers:
        _declare_transfer(db, group, closure, actor, transfer, today)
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
) -> SharingGroupOut | None:
    """None when the confirmation completed a closure that made the caller leave the group."""
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group, actor, closure = _lock_closure(db, user_id, group_public_id, closure_public_id)
    sharing_domain.ensure_closure_confirmable(closure.status)

    _confirm(db, closure, actor, now)
    _complete_if_ready(db, group, closure, today, now)

    db.commit()
    return _group_view_unless_left(db, group, actor, today)


def cancel_closure(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        closure_public_id: UUID,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    """
    Any active member can withdraw a closure that is not decided yet. Its periods are free again. A transfer that
    was accepted stays in the members' accounts as an ordinary transaction: it really happened.
    """
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group, actor, closure = _lock_closure(db, user_id, group_public_id, closure_public_id)
    sharing_domain.ensure_closure_cancellable(closure.status)

    sharing_repo.cancel_closure(db, closure, now)

    db.commit()
    return sharing_service.get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def resume_closure(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        closure_public_id: UUID,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    """
    Any active member puts a suspended closure back in progress, on the balances as they are now. Nobody confirmed
    it anymore: resuming does not count as a confirmation.
    """
    today = today or date.today()

    group, actor, closure = _lock_closure(db, user_id, group_public_id, closure_public_id)
    sharing_domain.ensure_closure_resumable(closure.status)

    closure.status = SharingClosureStatus.PENDING

    db.commit()
    return sharing_service.get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def declare_transfer(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        closure_public_id: UUID,
        payload: SharingTransferWrite,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    """
    A debtor declares a transfer he made to a member he owes. The balances changed: nobody confirmed anymore, but
    the debtor, who knows what he declares.
    """
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group, actor, closure = _lock_closure(db, user_id, group_public_id, closure_public_id)
    sharing_domain.ensure_closure_editable(closure.status)

    _declare_transfer(db, group, closure, actor, payload, today)
    _reset_confirmations(db, closure)
    _confirm(db, closure, actor, now)

    db.commit()
    return sharing_service.get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def withdraw_transfer(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        closure_public_id: UUID,
        transfer_public_id: UUID,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut:
    """The debtor takes back a transfer nobody accepted yet. Nobody confirmed anymore."""
    today = today or date.today()

    group, actor, closure = _lock_closure(db, user_id, group_public_id, closure_public_id)
    sharing_domain.ensure_closure_editable(closure.status)

    settlement = _require_transfer(closure, transfer_public_id)
    sharing_domain.ensure_transfer_awaiting_account(settlement.status)
    sharing_domain.ensure_transfer_declarer(settlement.from_member_id, actor.id)

    closure.settlements.remove(settlement)
    _reset_confirmations(db, closure)

    db.commit()
    return sharing_service.get_sharing_group(db, user_id=user_id, public_id=group.public_id, today=today)


def accept_transfer(
        db: Session,
        *,
        user_id: int,
        group_public_id: UUID,
        closure_public_id: UUID,
        transfer_public_id: UUID,
        payload: SharingTransferAcceptWrite,
        today: date | None = None,
        now: datetime | None = None,
) -> SharingGroupOut | None:
    """
    The member who received the transfer picks the account that got it. That records the transfer in both
    members' accounts, and counts as his confirmation of the closure. None when it completed a closure that made
    the caller leave the group.
    """
    today = today or date.today()
    now = now or datetime.now(timezone.utc)

    group, actor, closure = _lock_closure(db, user_id, group_public_id, closure_public_id)
    sharing_domain.ensure_closure_editable(closure.status)

    settlement = _require_transfer(closure, transfer_public_id)
    sharing_domain.ensure_transfer_awaiting_account(settlement.status)
    sharing_domain.ensure_transfer_receiver(settlement.to_member_id, actor.id)

    to_account = accounts_repo.get_accessible_account(db, user_id, payload.to_account_public_id)
    sharing_domain.ensure_distinct_accounts(settlement.from_account_id, to_account.id)

    periods = sharing_repo.list_periods(db, [group.id]).get(group.id, [])
    covered = [period for period in periods if period.closure_id == closure.id]
    source_amount, destination_amount = transfer_amounts(settlement.amount)
    transaction = Transaction(
        created_by_id=user_id,
        kind=TransactionKind.TRANSFER,
        currency=group.currency,
        label=sharing_domain.build_settlement_label(group.name),
        description=sharing_domain.build_settlement_description(covered),
        booked_on=settlement.transferred_on,
        postings=[
            Posting(account_id=settlement.from_account_id, amount=source_amount, currency=group.currency),
            Posting(account_id=to_account.id, amount=destination_amount, currency=group.currency),
        ],
    )
    db.add(transaction)
    db.flush()

    settlement.transaction_id = transaction.id
    settlement.to_account_id = to_account.id
    settlement.status = SharingSettlementStatus.AWAITING_CONFIRMATION

    _confirm(db, closure, actor, now)
    _complete_if_ready(db, group, closure, today, now)

    db.commit()
    return _group_view_unless_left(db, group, actor, today)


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
        group, list(reversed(closures)), periods, user_id,
        paid_by_user_id_by_period=sharing_repo.load_paid_totals(db, period_ids),
        income_by_member_by_period=sharing_repo.load_income_totals(db, period_ids),
    )


def _lock_closure(
        db: Session, user_id: int, group_public_id: UUID, closure_public_id: UUID,
) -> tuple[SharingGroup, SharingGroupMember, SharingClosure]:
    """The group is locked first, like every writer of the group; the actor must be an active member."""
    group = sharing_repo.get_accessible_sharing_group(db, user_id, group_public_id, for_update=True)
    actor = sharing_service._find_membership(group, user_id)
    sharing_domain.ensure_can_manage_closures(actor.status, archived=group.archived_at is not None)

    closure = sharing_repo.find_group_closure(db, group.id, closure_public_id)
    if closure is None:
        raise NotFoundError("Sharing closure not found")
    return group, actor, closure


def _require_transfer(closure: SharingClosure, transfer_public_id: UUID) -> SharingSettlement:
    settlement = next((s for s in closure.settlements if s.public_id == transfer_public_id), None)
    if settlement is None:
        raise NotFoundError("Sharing transfer not found")
    return settlement


def _confirm(db: Session, closure: SharingClosure, member: SharingGroupMember, now: datetime) -> None:
    if all(confirmation.member_id != member.id for confirmation in closure.confirmations):
        closure.confirmations.append(SharingClosureConfirmation(member_id=member.id, confirmed_at=now))
        db.flush()


def _reset_confirmations(db: Session, closure: SharingClosure) -> None:
    """The balances changed. Flushed at once: the same member can confirm again right after."""
    closure.confirmations.clear()
    db.flush()


@dataclass(frozen=True)
class _Lot:
    periods: list[SharingPeriod]  # every period of the group
    covered: list[SharingPeriod]  # the periods of the closure, oldest first
    lines: list[dict]  # the live lines of each covered period
    carried_in: dict[int, Decimal]  # what the closed period before the first one carried out


def _load_lot(db: Session, group: SharingGroup, closure: SharingClosure) -> _Lot:
    periods = sharing_repo.list_periods(db, [group.id])[group.id]
    covered = sorted((period for period in periods if period.closure_id == closure.id), key=lambda p: p.starts_on)

    member_id_by_user_id = {member.user_id: member.id for member in group.members}
    period_ids = [period.id for period in covered]
    paid = sharing_repo.load_paid_totals(db, period_ids)
    incomes = sharing_repo.load_income_totals(db, period_ids)
    lines = [
        sharing_domain.build_live_lines(
            period.terms,
            {member_id_by_user_id[user_id]: amount for user_id, amount in paid.get(period.id, {}).items()},
            incomes.get(period.id, {}),
        )
        for period in covered
    ]

    previous = sharing_domain.pick_previous_period(periods, covered[0])
    carried_in = (
        sharing_domain.build_carried_in(previous.balances)
        if previous is not None and previous.status is not SharingPeriodStatus.OPEN else {}
    )
    return _Lot(periods, covered, lines, carried_in)


def _declare_transfer(
        db: Session,
        group: SharingGroup,
        closure: SharingClosure,
        actor: SharingGroupMember,
        payload: SharingTransferWrite,
        today: date,
) -> SharingSettlement:
    sharing_domain.ensure_transfer_date(payload.transferred_on, today)
    receiver = sharing_domain.pick_active_member_by_public_id(group.members, payload.to_user_public_id)

    # The direction is checked against what is still due after the transfers declared so far.
    lot = _load_lot(db, group, closure)
    residuals = sharing_domain.build_lot_residuals(
        lot.lines, lot.carried_in, sharing_domain.build_declared_transfers(closure.settlements))
    sharing_domain.ensure_transfer_direction(residuals, actor.id, receiver.id)

    account = accounts_repo.get_accessible_account(db, actor.user_id, payload.from_account_public_id)
    settlement = SharingSettlement(
        from_member_id=actor.id,
        to_member_id=receiver.id,
        suggested_amount=sharing_domain.pick_suggested_amount(residuals, actor.id, receiver.id),
        amount=payload.amount,
        transferred_on=payload.transferred_on,
        status=SharingSettlementStatus.REQUESTED,
        from_account_id=account.id,
        created_by_id=actor.user_id,
    )
    closure.settlements.append(settlement)
    db.flush()
    return settlement


def _complete_if_ready(db: Session, group: SharingGroup, closure: SharingClosure, today: date, now: datetime) -> bool:
    active_ids = [member.id for member in group.members if member.status is SharingMemberStatus.ACTIVE]
    ready = sharing_domain.is_closure_ready(
        active_ids,
        [confirmation.member_id for confirmation in closure.confirmations],
        [settlement.status for settlement in closure.settlements],
    )
    ready = ready and _departures_settled(db, group, closure)
    if ready:
        _complete_closure(db, group, closure, today, now)
    return ready


def _group_view_unless_left(
        db: Session, group: SharingGroup, actor: SharingGroupMember, today: date,
) -> SharingGroupOut | None:
    """
    The group as the caller sees it. None when the call completed a closure that made him leave: a former member
    cannot read the group any more, so the answer is "done, nothing to show".
    """
    if actor.status is SharingMemberStatus.LEFT:
        return None
    return sharing_service.get_sharing_group(db, user_id=actor.user_id, public_id=group.public_id, today=today)


def _departures_settled(db: Session, group: SharingGroup, closure: SharingClosure) -> bool:
    """
    With `carry`, a member whose leave the closure reaches must owe nothing once the transfers are counted: nothing
    follows him past the closure. Without anybody leaving, the lot is not even loaded.
    """
    if all(member.leaves_on is None for member in group.members):
        return True

    lot = _load_lot(db, group, closure)
    departing = sharing_domain.pick_departing_members(group.members, max(period.ends_on for period in lot.covered))
    if not departing:
        return True

    residuals = sharing_domain.build_lot_residuals(
        lot.lines, lot.carried_in, sharing_domain.build_declared_transfers(closure.settlements),
    )
    return sharing_domain.is_departure_settled(
        residuals, [member.id for member in departing], closure.remainder_policy,
    )


def _complete_closure(
        db: Session, group: SharingGroup, closure: SharingClosure, today: date, now: datetime,
) -> None:
    """
    Freezes the periods of the closure. The group is locked: nothing moves while the balances are read.
    A period covering today exists before anything is closed, so the carry has a period to go to and the
    expenses still have an open one to land in. The members whose leave the closure reaches turn to LEFT.
    """
    sharing_service._create_missing_periods(db, group, today)
    sharing_service._attach_waiting_transactions(db, group)

    lot = _load_lot(db, group, closure)

    # Still the oldest open periods, without a gap, and over: the closure may have waited for its confirmations.
    sharing_domain.pick_closure_periods(
        [period for period in lot.periods if period.status is SharingPeriodStatus.OPEN],
        {period.id for period in lot.covered}, today,
    )

    closed_lines = sharing_domain.build_closure_lines(
        lot.lines, lot.carried_in, sharing_domain.build_declared_transfers(closure.settlements),
        closure.remainder_policy,
    )
    for period, lines in zip(lot.covered, closed_lines):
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

    for settlement in closure.settlements:
        if settlement.status is SharingSettlementStatus.AWAITING_CONFIRMATION:
            settlement.status = SharingSettlementStatus.CONFIRMED
            settlement.confirmed_at = now

    # The leave of a member is due once the closure reaches the end of the month he leaves after.
    closed_through = max(period.ends_on for period in lot.covered)
    for member in sharing_domain.pick_departing_members(group.members, closed_through):
        member.status = SharingMemberStatus.LEFT
        member.left_at = now
        member.leaves_on = None

    closure.status = SharingClosureStatus.COMPLETED
    closure.decided_at = now
    db.flush()

    # Rules still waiting for a vote may aim at a period that is closed now. Judged by the members still active:
    # those who just left no longer have to be covered.
    active_ids = [member.id for member in group.members if member.status is SharingMemberStatus.ACTIVE]
    still_open = [period for period in lot.periods if period.status is SharingPeriodStatus.OPEN]
    payers = sharing_service._payer_member_ids_by_period(db, group, still_open)
    sharing_domain.cancel_outdated_pending_terms(group.terms, still_open, active_ids, payers, today, now)
