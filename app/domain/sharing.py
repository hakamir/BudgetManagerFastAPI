from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from uuid import UUID

from dateutil.relativedelta import relativedelta

from app.models import SharingTerms, SharingTermsStatus, SharingSplitMode, SharingTermsShare, SharingGroup, \
    SharingPeriodUnit, SharingMemberStatus
from app.domain.errors import ConflictError


@dataclass(frozen=True)
class BalanceLine:
    member_id: int
    paid_amount: Decimal
    due_amount: Decimal
    carried_in_amount: Decimal
    settled_amount: Decimal
    net_amount: Decimal


@dataclass(frozen=True)
class PeriodBounds:
    starts_on: date
    ends_on: date


CENT = Decimal("0.01")
ZERO = Decimal("0")


def allocate_total(total: Decimal, weights: Mapping[int, Decimal], quantum: Decimal = CENT) -> dict[int, Decimal]:
    """
    Splits `total` between the keys of `weights`, proportionally to their weights, in whole
    multiples of `quantum` (the largest remainder method): the parts always add up to `total`.
    Ties on the remainders go to the lowest member id, so the result never depends on dict order.
    """
    if not weights:
        raise ValueError("Nothing to allocate to: no weights")

    weight_sum = sum(weights.values(), Decimal("0"))
    if weight_sum <= 0 or any(weight < 0 for weight in weights.values()):
        raise ValueError("Weights must be non-negative with a positive sum")

    units = total / quantum
    if units != units.to_integral_value():
        raise ValueError(f"{total} is not a multiple of {quantum}")

    negative = units < 0
    whole_units = int(abs(units))

    exact = {member_id: Fraction(whole_units) * Fraction(weight) / Fraction(weight_sum)
             for member_id, weight in weights.items()}
    floors = {member_id: share.numerator // share.denominator for member_id, share in exact.items()}

    leftover = whole_units - sum(floors.values())
    by_largest_remainder = sorted(weights, key=lambda member_id: (-(exact[member_id] - floors[member_id]), member_id))
    for member_id in by_largest_remainder[:leftover]:
        floors[member_id] += 1

    parts = {member_id: Decimal(count) * quantum for member_id, count in floors.items()}
    # Negative total (net refund): same split, opposite sign; never a "-0.00".
    return {member_id: -part if negative and part else part for member_id, part in parts.items()}


def pick_current_terms(terms: Iterable[SharingTerms], today: date) -> SharingTerms | None:
    accepted = (term for term in terms if term.status == SharingTermsStatus.ACCEPTED and term.effective_from <= today)

    return max(accepted, key=lambda term: term.effective_from, default=None)


def pick_pending_terms(terms: Iterable[SharingTerms]) -> SharingTerms | None:
    return next((term for term in terms if term.status == SharingTermsStatus.PENDING), None)


def build_split_weights(mode: SharingSplitMode, shares: Iterable[SharingTermsShare]):
    shares = list(shares)

    if mode == SharingSplitMode.EQUAL:
        if not shares:
            return {}

        weights = Decimal("100") / Decimal(len(shares))

        return {share.member_id: weights for share in shares}

    if mode == SharingSplitMode.INCOME_PRORATA:
        total_income = sum((share.declared_income or Decimal("0") for share in shares))

        if total_income <= 0:
            raise ValueError("Income prorata requires a positive total declared income")

        return {
            share.member_id: (
                    (share.declared_income or Decimal("0")) / total_income * Decimal("100")
            ) for share in shares
        }

    if mode == SharingSplitMode.MANUAL:
        return {
            share.member_id: share.weight or Decimal("0") for share in shares
        }

    raise ValueError(f"Unknown sharing split mode: {mode}")


def build_balance_lines(
        paid_by_member: Mapping[int, Decimal],
        weights: Mapping[int, Decimal],
        carried_in: Mapping[int, Decimal],
        settled_by_member: Mapping[int, Decimal] | None = None,
) -> dict[int, BalanceLine]:
    """One line per member, all keyed by member id (never by user id). net = paid - due + carried_in."""
    settled_by_member = settled_by_member or {}

    unknown_payers = set(paid_by_member) - set(weights)
    if unknown_payers:
        raise ValueError(f"Payers without a share: {sorted(unknown_payers)}")

    total_paid = sum(paid_by_member.values(), ZERO)
    due_by_member = allocate_total(total_paid, weights) if weights else {}

    lines = {}
    for member_id in sorted(set(weights) | set(carried_in) | set(settled_by_member)):
        paid = paid_by_member.get(member_id, ZERO)
        due = due_by_member.get(member_id, ZERO)
        carried = carried_in.get(member_id, ZERO)

        lines[member_id] = BalanceLine(
            member_id=member_id,
            paid_amount=paid,
            due_amount=due,
            carried_in_amount=carried,
            settled_amount=settled_by_member.get(member_id, ZERO),
            net_amount=paid - due + carried,
        )

    return lines


def build_member_public_ids(group: SharingGroup) -> dict[int, UUID]:
    return {
        member.id: member.user.public_id for member in group.members
    }


def build_first_period(today: date, unit: SharingPeriodUnit, count: int) -> PeriodBounds:
    """First period of a new group: it starts on the 1st of the current month, so the current month is covered"""
    starts_on = today.replace(day=1)

    match unit:
        case SharingPeriodUnit.DAY:
            following = starts_on + timedelta(days=count)
        case SharingPeriodUnit.WEEK:
            following = starts_on + timedelta(weeks=count)
        case SharingPeriodUnit.MONTH:
            following = starts_on + relativedelta(months=count)
    return PeriodBounds(starts_on, following - timedelta(days=1))


def ensure_can_invite_members(actor_status: SharingMemberStatus,  *,  archived: bool) -> None:
    """Only active members bring people in: an invitee has no accepted the group's rules yet."""
    if archived:
        raise ConflictError("Sharing group is archived")

    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can invite")


def ensure_can_be_invited(current_status: SharingMemberStatus | None) -> None:
    """`None`: Never part of the group. A member who left can be invited again"""
    match current_status:
        case SharingMemberStatus.ACTIVE:
            raise ConflictError("User is already a member of the group")
        case SharingMemberStatus.INVITED:
            raise ConflictError("User has already been invited")


def ensure_can_respond_to_invitation(current_status: SharingMemberStatus, *, archived: bool) -> None:
    """Only INVITED members can respond to invitations"""
    if archived:
        raise ConflictError("Sharing group is archived")

    if current_status is not SharingMemberStatus.INVITED:
        raise ConflictError("Only invited members can respond to invitations")
