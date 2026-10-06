from collections.abc import Iterable, Mapping, Sequence, Iterator
from dataclasses import dataclass
from datetime import date, timedelta, datetime
from decimal import Decimal
from fractions import Fraction
from itertools import islice
from uuid import UUID

from dateutil.relativedelta import relativedelta

from app.models import SharingTerms, SharingTermsStatus, SharingSplitMode, SharingTermsShare, SharingGroup, \
    SharingPeriodUnit, SharingMemberStatus, SharingPeriod, SharingPeriodStatus, SharingZeroIncomePolicy, Posting, \
    TransactionKind, SharingGroupMember, SharingIncomeAllocation
from app.domain.errors import ConflictError, InvalidInputError, ForbiddenError, NotFoundError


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


@dataclass(frozen=True)
class ShareInput:
    member_id: int
    weight: Decimal | None = None


@dataclass(frozen=True)
class PeriodMerge:
    """Past unclosed periods folded into the oldest one: the survivor takes the range, the count, and the latest rules."""
    survivor: SharingPeriod
    absorbed: tuple[SharingPeriod, ...]
    ends_on: date
    merged_count: int
    terms: SharingTerms


@dataclass(frozen=True)
class ShareInput:
    member_id: int
    weight: Decimal | None = None


CENT = Decimal("0.01")
ZERO = Decimal("0")
MAX_PERIODS_PER_BATCH = 24

PERIOD_MAX_COUNT: dict[SharingPeriodUnit, int] = {
    SharingPeriodUnit.DAY: 365,  # Ignore leap years for now
    SharingPeriodUnit.WEEK: 52,
    SharingPeriodUnit.MONTH: 12,
}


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
    """The group rules in force on `today`; a period starting on that date follows them too. Period-only rules never are."""
    accepted = (
        term for term in terms
        if term.status == SharingTermsStatus.ACCEPTED and not term.period_only and term.effective_from <= today
    )

    return max(accepted, key=lambda term: term.effective_from, default=None)


def pick_pending_terms(terms: Iterable[SharingTerms]) -> SharingTerms | None:
    return next((term for term in terms if term.status == SharingTermsStatus.PENDING), None)


def _member_incomes(shares: Iterable[SharingTermsShare], incomes: Mapping[int, Decimal]) -> dict[int, Decimal]:
    """Income allocated to the period for each member holding a share (others do not take part)."""
    return {share.member_id: incomes.get(share.member_id, ZERO) for share in shares}


def build_split_weights(
        mode: SharingSplitMode,
        shares: Iterable[SharingTermsShare],
        incomes: Mapping[int, Decimal],
) -> dict[int, Decimal]:
    """Weights in percent per member id. `incomes` are the incomes allocated to the period, per member id."""
    shares = list(shares)

    if mode == SharingSplitMode.EQUAL:
        if not shares:
            return {}

        weights = Decimal("100") / Decimal(len(shares))

        return {share.member_id: weights for share in shares}

    if mode == SharingSplitMode.INCOME_PRORATA:
        member_incomes = _member_incomes(shares, incomes)
        total_income = sum(member_incomes.values(), ZERO)

        if total_income <= 0:
            # No income allocated in the period: nothing to be proportional to, split equally.
            return build_split_weights(SharingSplitMode.EQUAL, shares, incomes)

        return {member_id: income / total_income * Decimal("100") for member_id, income in member_incomes.items()}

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
        excluded: Iterable[int] = (),
) -> dict[int, BalanceLine]:
    """
    One line per member, all keyed by member id (never by user id). Net = paid - due + carried_in.
    An excluded member's payments are not counted: its line shows paid = 0.
    """
    settled_by_member = settled_by_member or {}
    excluded = set(excluded)

    unknown_payers = set(paid_by_member) - set(weights)
    if unknown_payers:
        raise ValueError(f"Payers without a share: {sorted(unknown_payers)}")

    counted = {member_id: paid for member_id, paid in paid_by_member.items() if member_id not in excluded}
    total_paid = sum(counted.values(), ZERO)
    due_by_member = allocate_total(total_paid, weights) if weights else {}

    lines = {}
    for member_id in sorted(set(weights) | set(carried_in) | set(settled_by_member)):
        paid = counted.get(member_id, ZERO)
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


def build_period_bounds(starts_on: date, unit: SharingPeriodUnit, count: int) -> PeriodBounds:
    match unit:
        case SharingPeriodUnit.DAY:
            following = starts_on + timedelta(days=count)
        case SharingPeriodUnit.WEEK:
            following = starts_on + timedelta(weeks=count)
        case SharingPeriodUnit.MONTH:
            following = starts_on + relativedelta(months=count)
    return PeriodBounds(starts_on, following - timedelta(days=1))


def build_first_period(today: date, unit: SharingPeriodUnit, count: int) -> PeriodBounds:
    """First period of a new group: it starts on the 1st of the current month, so the current month is covered"""
    return build_period_bounds(today.replace(day=1), unit, count)


def _following_periods(last_ends_on: date, unit: SharingPeriodUnit, count: int) -> Iterator[PeriodBounds]:
    starts_on = last_ends_on + timedelta(days=1)
    while True:
        bounds = build_period_bounds(starts_on, unit, count)
        yield bounds
        starts_on = bounds.ends_on + timedelta(days=1)


def build_missing_periods(last_ends_on: date, unit: SharingPeriodUnit, count: int, today: date) -> list[PeriodBounds]:
    """Periods to create after the last one so that one of them covers `today` (none if it already is)."""
    missing: list[PeriodBounds] = []
    for bounds in _following_periods(last_ends_on, unit, count):
        if bounds.starts_on > today:
            break
        missing.append(bounds)
    return missing


def build_future_periods(last_ends_on: date, unit: SharingPeriodUnit, count: int, how_many: int) -> list[PeriodBounds]:
    if not 1 <= how_many <= MAX_PERIODS_PER_BATCH:
        raise InvalidInputError(f"Create between 1 and {MAX_PERIODS_PER_BATCH} periods at once")
    return list(islice(_following_periods(last_ends_on, unit, count), how_many))


def pick_terms_for_new_period(terms: Iterable[SharingTerms], today: date) -> SharingTerms | None:
    """A new period adopts the upcoming rules if there are any, else those in force."""
    terms = list(terms)
    return pick_upcoming_terms(terms, today) or pick_current_terms(terms, today)


def plan_period_merge(open_periods: Iterable[SharingPeriod], today: date) -> PeriodMerge | None:
    """
    Past periods still open merge into the oldest one. Delete the absorbed rows BEFORE extending the
    survivor: the exclusion constraint forbids overlapping periods.
    """
    past = sorted(
        (period for period in open_periods if period.status is SharingPeriodStatus.OPEN and period.ends_on < today),
        key=lambda period: period.starts_on,
    )
    if len(past) < 2:
        return None

    survivor, *absorbed = past
    latest = past[-1]
    return PeriodMerge(
        survivor=survivor,
        absorbed=tuple(absorbed),
        ends_on=latest.ends_on,
        merged_count=sum(period.merged_count for period in past),
        terms=latest.terms,
    )


def build_merge_planned_on(open_periods: Iterable[SharingPeriod], today: date) -> date | None:
    """Day of the next merge: the day after the current period ends if an older period is still unclosed."""
    unclosed = [period for period in open_periods if period.status is SharingPeriodStatus.OPEN]
    current = next((period for period in unclosed if period.starts_on <= today <= period.ends_on), None)
    if current is None or not any(period.ends_on < current.starts_on for period in unclosed):
        return None
    return current.ends_on + timedelta(days=1)


def ensure_period_deletable(period: SharingPeriod, today: date) -> None:
    """Only a period that has not started: its status and settlements forbid nothing, since none can exist yet."""
    if period.starts_on <= today:
        raise ConflictError("Only a period that has not started can be deleted")


def ensure_can_manage_periods(actor_status: SharingMemberStatus, *, archived: bool) -> None:
    if archived:
        raise ConflictError("Sharing group is archived")
    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can manage periods")


def rebase_future_periods(periods: Iterable[SharingPeriod], terms: SharingTerms, today: date) -> None:
    """Accepted rules govern every period that has not started (see rebase_open_period for the current one)."""
    for period in periods:
        if period.status is SharingPeriodStatus.OPEN and period.starts_on > today:
            period.terms = terms


def ensure_can_invite_members(actor_status: SharingMemberStatus, *, archived: bool) -> None:
    """Only active members bring people in: an invitee has not accepted the group's rules yet."""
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


def ensure_can_propose_terms(actor_status: SharingMemberStatus, *, archived: bool) -> None:
    if archived:
        raise ConflictError("Sharing group is archived")

    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can propose terms")


def ensure_valid_period_length(unit: SharingPeriodUnit, count: int) -> None:
    maximum = PERIOD_MAX_COUNT[unit]
    if not 1 <= count <= maximum:
        raise InvalidInputError(f"A period lasts between 1 and {maximum} ({unit.value})")


def resolve_terms_effective_from(apply_immediately: bool, latest: SharingPeriod) -> date:
    if not apply_immediately:
        return latest.ends_on + timedelta(days=1)
    if latest.status is not SharingPeriodStatus.OPEN:
        raise ConflictError("The current period is closed: rules can only apply from the next one")
    return latest.starts_on


def ensure_terms_can_be_proposed(terms: Iterable[SharingTerms]) -> None:
    if any(term.status is SharingTermsStatus.PENDING for term in terms):
        raise ConflictError("A proposal is already pending")


def build_terms_shares(
        mode: SharingSplitMode,
        requested: Iterable[ShareInput],
        active_member_ids: Iterable[int]
) -> list[SharingTermsShare]:
    """Share rows of a proposal. They cover exactly the active members: a payer without a share would break build_balance_lines"""
    requested = list(requested)
    active = sorted(set(active_member_ids))

    if mode in (SharingSplitMode.EQUAL, SharingSplitMode.INCOME_PRORATA):
        # Nothing to store: an income_prorata split reads the incomes allocated to each period.
        if requested:
            raise InvalidInputError("This split mode takes no shares")
        return [SharingTermsShare(member_id=member_id) for member_id in active]

    if mode is not SharingSplitMode.MANUAL:
        raise ValueError(f"Unknown split mode: {mode}")

    if sorted(share.member_id for share in requested) != active:
        raise InvalidInputError("Shares must cover each active members exactly once")
    if any(share.weight is None for share in requested):
        raise InvalidInputError("Manual split requires weights, for each member")
    if sum((share.weight or ZERO for share in requested), ZERO) != Decimal("100"):
        raise InvalidInputError("Weights must sum to 100")

    return [
        SharingTermsShare(member_id=share.member_id, weight=share.weight)
        for share in sorted(requested, key=lambda share: share.member_id)
    ]


def decide_terms(approvals: Mapping[int, bool], active_member_ids: Iterable[int]) -> SharingTermsStatus:
    """Unanimity of the actives members: one refusal rejects, all approvals accept, Votes of former members are ignored"""
    active = set(active_member_ids)

    if any(not approved for member_id, approved in approvals.items() if member_id in active):
        return SharingTermsStatus.REJECTED
    if active and all(approvals.get(member_id) is True for member_id in active):
        return SharingTermsStatus.ACCEPTED
    return SharingTermsStatus.PENDING


def supersede_accepted_terms(terms: Iterable[SharingTerms], effective_from: date) -> None:
    """
    Newly accepted rules replace those accepted for the same start date: the unique index
    allows one accepted line per (group, effective_from). Call it BEFORE the new terms
    become accepted, so they never supersede themselves.
    """
    for term in terms:
        if term.status is SharingTermsStatus.ACCEPTED and term.effective_from == effective_from:
            term.status = SharingTermsStatus.CANCELLED


def supersede_upcoming_terms(terms: Iterable[SharingTerms], accepted: SharingTerms, today: date) -> None:
    """Rules accepted later win: other accepted rules not in force yet are dropped, every future period follows `accepted`."""
    for term in terms:
        if term is not accepted and term.status is SharingTermsStatus.ACCEPTED and term.effective_from > today:
            term.status = SharingTermsStatus.CANCELLED


def ensure_can_vote_on_terms(
        actor_status: SharingMemberStatus,
        terms_status: SharingTermsStatus,
        *,
        has_voted: bool,
        archived: bool,
) -> None:
    if archived:
        raise ConflictError("Sharing group is archived")
    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can vote")
    if terms_status is not SharingTermsStatus.PENDING:
        raise ConflictError("These rules are no longer pending")
    if has_voted:
        raise ConflictError("You have already voted on these rules")


def is_terms_stale(
        terms: SharingTerms,
        latest: SharingPeriod,
        active_member_ids: Iterable[int],
        payer_member_ids: Iterable[int],
) -> bool:
    """Obsolete once the start date is no longer allowed, the members changed, or an immediate split misses a payer."""
    covered = {share.member_id for share in terms.shares}
    if terms.effective_from not in allowed_terms_start_dates(latest) or covered != set(active_member_ids):
        return True
    return terms.effective_from == latest.starts_on and not set(payer_member_ids) <= covered


def cancel_stale_pending_terms(
        terms: Iterable[SharingTerms],
        latest: SharingPeriod,
        active_member_ids: Iterable[int],
        payer_member_ids: Iterable[int],
        now: datetime,
) -> None:
    """Frees the "one pending proposal" slot taken by a proposal nobody can accept anymore."""
    active, payers = list(active_member_ids), list(payer_member_ids)
    for term in terms:
        if term.status is SharingTermsStatus.PENDING and is_terms_stale(term, latest, active, payers):
            term.status = SharingTermsStatus.CANCELLED
            term.decided_at = now


def pick_upcoming_terms(terms: Iterable[SharingTerms], today: date) -> SharingTerms | None:
    """Accepted rules that are not in force yet."""
    accepted = (
        term for term in terms
        if term.status is SharingTermsStatus.ACCEPTED and not term.period_only and term.effective_from > today
    )
    return min(accepted, key=lambda term: term.effective_from, default=None)


def allowed_terms_start_dates(latest: SharingPeriod) -> set[date]:
    """Rules start with the next period, or with the open period itself (immediate application)."""
    dates = {latest.ends_on + timedelta(days=1)}
    if latest.status is SharingPeriodStatus.OPEN:
        dates.add(latest.starts_on)
    return dates


def ensure_terms_target_open(status: SharingPeriodStatus) -> None:
    """A closed period has frozen balances: its rules can no longer change."""
    if status is not SharingPeriodStatus.OPEN:
        raise ConflictError("This period is closed: its rules can no longer change")


def is_terms_target_past(target: SharingPeriod, today: date) -> bool:
    """A past period takes rules of its own; the current and the future ones take rules from their start on."""
    return target.ends_on < today


def pick_governed_periods(
        open_periods: Iterable[SharingPeriod], target: SharingPeriod, *, period_only: bool,
) -> list[SharingPeriod]:
    """The open periods rules aimed at `target` govern: it alone (period_only), or it and every later one."""
    if period_only:
        return [target] if target.status is SharingPeriodStatus.OPEN else []

    return sorted(
        (
            period for period in open_periods
            if period.status is SharingPeriodStatus.OPEN and period.starts_on >= target.starts_on
        ),
        key=lambda period: period.starts_on,
    )


def is_terms_outdated(
        terms: SharingTerms,
        open_periods: Iterable[SharingPeriod],
        active_member_ids: Iterable[int],
        payer_member_ids_by_period: Mapping[int, Iterable[int]],
        today: date,
) -> bool:
    """
    Obsolete once nobody can accept it anymore: its target is gone (deleted, absorbed by a merge) or closed,
    a "from P" proposal aims at a period that has since ended, the members changed, or a member who paid in a
    governed period has no share.
    """
    open_periods = list(open_periods)
    target = next((period for period in open_periods if period.id == terms.target_period_id), None)
    if terms.target_period_id is None or target is None or target.status is not SharingPeriodStatus.OPEN:
        return True
    if not terms.period_only and is_terms_target_past(target, today):
        return True

    covered = {share.member_id for share in terms.shares}
    if covered != set(active_member_ids):
        return True

    governed = pick_governed_periods(open_periods, target, period_only=bool(terms.period_only))
    payers = set().union(*(payer_member_ids_by_period.get(period.id, ()) for period in governed))
    return not payers <= covered


def cancel_outdated_pending_terms(
        terms: Iterable[SharingTerms],
        open_periods: Iterable[SharingPeriod],
        active_member_ids: Iterable[int],
        payer_member_ids_by_period: Mapping[int, Iterable[int]],
        today: date,
        now: datetime,
) -> None:
    """Frees the "one pending proposal" slot taken by a proposal nobody can accept anymore."""
    open_periods, active = list(open_periods), list(active_member_ids)
    for term in terms:
        if term.status is SharingTermsStatus.PENDING and is_terms_outdated(
                term, open_periods, active, payer_member_ids_by_period, today,
        ):
            term.status = SharingTermsStatus.CANCELLED
            term.decided_at = now


def rebase_governed_periods(
        open_periods: Iterable[SharingPeriod], target: SharingPeriod, terms: SharingTerms, *, period_only: bool,
) -> None:
    """Accepted rules govern their target alone (period_only) or the target and every later open period."""
    for period in pick_governed_periods(open_periods, target, period_only=period_only):
        period.terms = terms


def supersede_terms_from(terms: Iterable[SharingTerms], accepted: SharingTerms) -> None:
    """
    Rules accepted later win. Group rules replace the accepted group rules starting with or after them (every
    period from their start on follows them); period-only rules replace those of the same period. Call it BEFORE
    `accepted` becomes accepted, then flush: the unique indexes allow one accepted line per start date.
    """
    for term in terms:
        if term is accepted or term.status is not SharingTermsStatus.ACCEPTED:
            continue
        if accepted.period_only:
            replaced = bool(term.period_only) and term.effective_from == accepted.effective_from
        else:
            replaced = not term.period_only and term.effective_from >= accepted.effective_from
        if replaced:
            term.status = SharingTermsStatus.CANCELLED


def ensure_payers_have_share(payer_member_ids: Iterable[int], share_member_ids: Iterable[int]) -> None:
    """Immediate rules re-split what was already paid: every payer of the period needs a share."""
    if not set(payer_member_ids) <= set(share_member_ids):
        raise ConflictError("A former member paid in this period: rules can only apply from the next one")


def rebase_open_period(period: SharingPeriod, terms: SharingTerms) -> None:
    """Rules starting with the open period govern it from now on (its balances are computed live)."""
    if period.status is SharingPeriodStatus.OPEN and period.starts_on == terms.effective_from:
        period.terms = terms


def resolve_zero_income_policy(
        mode: SharingSplitMode,
        requested: SharingZeroIncomePolicy | None,
) -> SharingZeroIncomePolicy:
    """The policy only exists for an income_prorata split; elsewhere asking for one is an input error."""
    if requested is None:
        return SharingZeroIncomePolicy.REIMBURSE
    if mode is not SharingSplitMode.INCOME_PRORATA:
        raise InvalidInputError("A zero income policy only applies to an income_prorata split")
    return requested


def build_excluded_member_ids(
        mode: SharingSplitMode,
        policy: SharingZeroIncomePolicy,
        shares: Iterable[SharingTermsShare],
        incomes: Mapping[int, Decimal],
) -> set[int]:
    """
    Members whose payments are left out of the split: those without income in the period under the EXCLUDE
    policy. Nobody is excluded when nobody has an income (the split falls back to equal).
    """
    if mode is not SharingSplitMode.INCOME_PRORATA or policy is not SharingZeroIncomePolicy.EXCLUDE:
        return set()

    member_incomes = _member_incomes(shares, incomes)
    if sum(member_incomes.values(), ZERO) <= 0:
        return set()
    return {member_id for member_id, income in member_incomes.items() if income == 0}


def ensure_can_book_shared_transaction(actor_status: SharingMemberStatus, *, archived: bool) -> None:
    if archived:
        raise ConflictError("Sharing group is archived")
    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can book shared transactions")


def ensure_matches_group_currency(currency: str, group_currency: str) -> None:
    if currency != group_currency:
        raise InvalidInputError(f"A shared transaction uses the group currency ({group_currency})")


def pick_booking_period(open_periods: Sequence[SharingPeriod], booked_on: date) -> SharingPeriod | None:
    """
    The open period a shared transaction is booked in: the one containing its date, or the first
    open one when the date is older (a forgotten expense keeps its date but is charged to the
    first period that can still take it). `None` past the last period or in a gap: the transaction
    waits for the period that will cover its date.
    """
    ordered = sorted(open_periods, key=lambda period: period.starts_on)
    if not ordered:
        raise ConflictError("The group has no open period")

    containing = next((period for period in ordered if period.starts_on <= booked_on <= period.ends_on), None)
    if containing is not None:
        return containing
    if booked_on < ordered[0].starts_on:
        return ordered[0]
    return None


def ensure_payer_has_share(payer_member_id: int, share_member_ids: Iterable[int]) -> None:
    if payer_member_id not in set(share_member_ids):
        raise ConflictError("The payer has no share in the rules of this period")


def ensure_sharing_period_open(status: SharingPeriodStatus) -> None:
    """A closed period locks its transactions: its balances are frozen."""
    if status is not SharingPeriodStatus.OPEN:
        raise ConflictError("This transaction belongs to a closed sharing period")


def build_income_amount(postings: Iterable[Posting]) -> Decimal:
    """Amount of an income: what its account leg credits (the category leg is the mirror image)."""
    return sum((posting.amount for posting in postings if posting.account_id is not None), ZERO)


def build_income_amount_for_allocations(income_allocations: Iterable[SharingIncomeAllocation]) -> Decimal:
    return sum((income_allocation.amount for income_allocation in income_allocations), ZERO)


def ensure_can_allocate_income(actor_status: SharingMemberStatus, *, archived: bool) -> None:
    if archived:
        raise ConflictError("Sharing group is archived")
    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can allocate incomes")


def ensure_income_transaction(kind: TransactionKind) -> None:
    if kind is not TransactionKind.INCOME:
        raise InvalidInputError("Only an income can be allocated to a sharing group")


def ensure_allocation_within_income(
        *,
        amount: Decimal,
        income_amount: Decimal,
        allocated_income_amounts: Decimal,
        current_allocation_amount: Decimal,
) -> None:
    if amount > income_amount:
        raise InvalidInputError("The allocated amount cannot exceed the income")
    if (amount + allocated_income_amounts - current_allocation_amount) > income_amount:
        raise InvalidInputError("The allocated amount exceeds the available amount after other group's allocations")


def ensure_allocation_owner(allocation_member_id: int, actor_member_id: int) -> None:
    """A joint-account co-holder may see the income, but only whoever allocated it can change it."""
    if allocation_member_id != actor_member_id:
        raise ConflictError("This income is already allocated to the group by another member")


def ensure_income_allocations_still_valid(kind: TransactionKind, amount: Decimal, allocated: Sequence[Decimal]) -> None:
    """An income feeding sharing groups keeps its kind and keeps covering the total allocated to all its groups."""
    if not allocated:
        return
    if kind is not TransactionKind.INCOME:
        raise ConflictError("This income feeds a sharing group: remove its allocations first")
    if amount < sum(allocated, ZERO):
        raise ConflictError("The income cannot drop below the total allocated to sharing groups")


def ensure_can_delete_sharing_group(
        member: SharingGroupMember | None,
        group: SharingGroup,
        period_statuses: Iterable[SharingPeriodStatus],
) -> None:
    """Only the creator deletes a group, and only while no period was closed: closed periods hold frozen balances."""
    if member is None:
        raise NotFoundError("Sharing group not found")
    if group.created_by_id != member.user_id:
        raise ForbiddenError("Only the creator of a sharing group can delete it")
    if any(status is not SharingPeriodStatus.OPEN for status in period_statuses):
        raise ConflictError("A group with closed periods cannot be deleted: archive it instead")


def ensure_can_manage_shared_transactions(actor_status: SharingMemberStatus, *, archived: bool) -> None:
    if archived:
        raise ConflictError("Sharing group is archived")
    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can link or unlink transactions")


def ensure_shareable_transaction(kind: TransactionKind) -> None:
    if kind is not TransactionKind.EXPENSE:
        raise InvalidInputError("Only an expense can belong to a sharing group")


def ensure_not_shared_elsewhere(current_group_id: int | None, group_id: int) -> None:
    """A transaction belongs to at most one group: moving it means unlinking it first."""
    if current_group_id is not None and current_group_id != group_id:
        raise ConflictError("This transaction belongs to another sharing group")


def covers_member(terms: SharingTerms, member_id: int) -> bool:
    return any(share.member_id == member_id for share in terms.shares)


def build_member_share(mode: SharingSplitMode, member_id: int) -> SharingTermsShare:
    """A share that changes nobody's part but the member's own: weight 0 (manual); other modes store no value."""
    if mode in (SharingSplitMode.EQUAL, SharingSplitMode.INCOME_PRORATA):
        return SharingTermsShare(member_id=member_id)
    if mode is SharingSplitMode.MANUAL:
        return SharingTermsShare(member_id=member_id, weight=ZERO)
    raise ValueError(f"Unknown split mode: {mode}")


def build_shares_with_member(
        shares: Iterable[SharingTermsShare], mode: SharingSplitMode, member_id: int,
) -> list[SharingTermsShare]:
    """New rows copying `shares` (a row belongs to one terms), plus the member's if missing."""
    copies = [SharingTermsShare(member_id=share.member_id, weight=share.weight) for share in shares]
    if all(copy.member_id != member_id for copy in copies):
        copies.append(build_member_share(mode, member_id))
    return copies


def pick_unused_accepted_terms(terms: Iterable[SharingTerms], latest: SharingPeriod) -> list[SharingTerms]:
    """Accepted rules starting after the latest period: no period uses them yet, so they can still change."""
    return [
        term for term in terms
        if term.status is SharingTermsStatus.ACCEPTED and term.effective_from > latest.ends_on
    ]


def is_prorata_unavailable(
        mode: SharingSplitMode, shares: Iterable[SharingTermsShare], incomes: Mapping[int, Decimal],
) -> bool:
    """An income_prorata split with no income in the period has nothing to weigh: balances fall back to equal."""
    return mode is SharingSplitMode.INCOME_PRORATA and sum(_member_incomes(shares, incomes).values(), ZERO) <= 0
