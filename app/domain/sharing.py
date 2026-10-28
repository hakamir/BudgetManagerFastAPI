from collections.abc import Iterable, Mapping, Sequence, Iterator, Collection
from dataclasses import dataclass
from datetime import date, timedelta, datetime
from decimal import Decimal
from fractions import Fraction
from itertools import islice
from uuid import UUID

from dateutil.relativedelta import relativedelta

from app.models import SharingTerms, SharingTermsStatus, SharingSplitMode, SharingTermsShare, SharingGroup, \
    SharingMemberStatus, SharingPeriod, SharingPeriodStatus, SharingZeroIncomePolicy, Posting, \
    TransactionKind, SharingGroupMember, SharingIncomeAllocation, SharingPeriodBalance, SharingSettlementStatus, \
    SharingClosureStatus, SharingRemainderPolicy, SharingSettlement
from app.domain.errors import ConflictError, InvalidInputError, ForbiddenError, NotFoundError, LeaveBlockedError


@dataclass(frozen=True)
class BalanceLine:
    member_id: int
    paid_amount: Decimal
    due_amount: Decimal
    carried_in_amount: Decimal
    settled_amount: Decimal
    net_amount: Decimal
    carried_out_amount: Decimal = Decimal("0")  # frozen on closure: what moves to the period that follows
    waived_amount: Decimal = Decimal("0")  # frozen on closure: what the members forgave


@dataclass(frozen=True)
class PeriodBounds:
    starts_on: date
    ends_on: date


@dataclass(frozen=True)
class ShareInput:
    member_id: int
    weight: Decimal | None = None


CENT = Decimal("0.01")
ZERO = Decimal("0")
MAX_PERIODS_PER_BATCH = 24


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


def build_period_bounds(starts_on: date) -> PeriodBounds:
    """A period is one calendar month: it starts on the 1st and ends on the last day of the month (leap years included)."""
    return PeriodBounds(starts_on, starts_on + relativedelta(months=1) - timedelta(days=1))


def build_first_period(today: date) -> PeriodBounds:
    """First period of a new group: it starts on the 1st of the current month, so the current month is covered"""
    return build_period_bounds(today.replace(day=1))


def _following_periods(last_ends_on: date) -> Iterator[PeriodBounds]:
    starts_on = last_ends_on + timedelta(days=1)
    while True:
        bounds = build_period_bounds(starts_on)
        yield bounds
        starts_on = bounds.ends_on + timedelta(days=1)


def build_missing_periods(period_starts: Collection[date], today: date) -> list[PeriodBounds]:
    """
    Every month from the first period up to the one covering `today` that has no period yet: the months after the
    last period, and the gap a deleted future period left once its month has come.
    """
    if not period_starts:
        raise ValueError("A sharing group always has a period")

    existing = set(period_starts)
    missing: list[PeriodBounds] = []
    bounds = build_period_bounds(min(existing))
    while bounds.starts_on <= today:
        if bounds.starts_on not in existing:
            missing.append(bounds)
        bounds = build_period_bounds(bounds.ends_on + timedelta(days=1))
    return missing


def build_future_periods(last_ends_on: date, how_many: int) -> list[PeriodBounds]:
    if not 1 <= how_many <= MAX_PERIODS_PER_BATCH:
        raise InvalidInputError(f"Create between 1 and {MAX_PERIODS_PER_BATCH} periods at once")
    return list(islice(_following_periods(last_ends_on), how_many))


def ensure_period_deletable(period: SharingPeriod, today: date) -> None:
    """Only a period that has not started: its status and settlements forbid nothing, since none can exist yet."""
    if period.starts_on <= today:
        raise ConflictError("Only a period that has not started can be deleted")


def ensure_can_manage_periods(actor_status: SharingMemberStatus, *, archived: bool) -> None:
    if archived:
        raise ConflictError("Sharing group is archived")
    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can manage periods")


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
    Newly accepted group rules replace those accepted for the same start date: the unique index
    allows one accepted line per (group, effective_from) among the group rules. Call it BEFORE the
    new terms become accepted, so they never supersede themselves. Period-only rules are left alone.
    """
    for term in terms:
        if (term.status is SharingTermsStatus.ACCEPTED and not term.period_only
                and term.effective_from == effective_from):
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


def pick_upcoming_terms(terms: Iterable[SharingTerms], today: date) -> SharingTerms | None:
    """Accepted rules that are not in force yet."""
    accepted = (
        term for term in terms
        if term.status is SharingTermsStatus.ACCEPTED and not term.period_only and term.effective_from > today
    )
    return min(accepted, key=lambda term: term.effective_from, default=None)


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
    Obsolete once nobody can accept it anymore: its target is gone (deleted) or closed, a "from P" proposal aims at a
    period that has since ended, the members changed, or a member who paid in a governed period has no share.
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


def rebase_following_periods(
        periods: Iterable[SharingPeriod], previous: SharingTerms, terms: SharingTerms, *, after: date,
) -> None:
    """The open periods starting after `after` that follow the `previous` rules follow `terms` instead."""
    for period in periods:
        if period.status is SharingPeriodStatus.OPEN and period.starts_on > after and period.terms is previous:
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
    """Rules re-split what was already paid in the periods they govern: every payer needs a share."""
    if not set(payer_member_ids) <= set(share_member_ids):
        raise ConflictError("A former member paid in a period these rules would govern")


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


def build_live_lines(
        terms: SharingTerms,
        paid_by_member: Mapping[int, Decimal],
        income_by_member: Mapping[int, Decimal],
        carried_in: Mapping[int, Decimal] | None = None,
) -> dict[int, BalanceLine]:
    """The lines of an open period, computed with its own rules (never the ones in force today)."""
    weights = build_split_weights(terms.split_mode, terms.shares, income_by_member)
    excluded = build_excluded_member_ids(
        terms.split_mode, terms.zero_income_policy, terms.shares, income_by_member)
    return build_balance_lines(
        paid_by_member=paid_by_member, weights=weights, carried_in=carried_in or {}, excluded=excluded)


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


def pick_period_covering(periods: Iterable[SharingPeriod], day: date) -> SharingPeriod | None:
    """The period whose dates contain `day`, whatever its status (periods of a group never overlap)."""
    return next((period for period in periods if period.starts_on <= day <= period.ends_on), None)


def build_snapshot_lines(balances: Iterable[SharingPeriodBalance]) -> list[BalanceLine]:
    """Balance lines of a closed period, read as frozen at closure (nothing is recomputed). Net = paid - due + carried_in."""
    return [
        BalanceLine(
            member_id=balance.member_id,
            paid_amount=balance.paid_amount,
            due_amount=balance.due_amount,
            carried_in_amount=balance.carried_in_amount,
            settled_amount=balance.settled_amount,
            net_amount=balance.paid_amount - balance.due_amount + balance.carried_in_amount,
            carried_out_amount=balance.carried_out_amount,
            waived_amount=balance.waived_amount,
        )
        for balance in sorted(balances, key=lambda balance: balance.member_id)
    ]


def ensure_payer_has_share(payer_member_id: int, share_member_ids: Iterable[int]) -> None:
    if payer_member_id not in set(share_member_ids):
        raise ConflictError("The payer has no share in the rules of this period")


def ensure_account_holders_take_part(
        holder_user_ids: Iterable[int], members_by_user_id: Mapping[int, SharingGroupMember], booked_on: date,
) -> None:
    """
    Every holder of a joint account pays from it: an expense of that account is shared only if each holder is an
    active member of the group who does not leave before its date. Checked when the expense is written.
    """
    for user_id in holder_user_ids:
        member = members_by_user_id.get(user_id)
        if member is None or member.status is not SharingMemberStatus.ACTIVE:
            raise ConflictError("Every holder of this account must be an active member of the group to share it")
        if member.leaves_on is not None and booked_on > member.leaves_on:
            raise ConflictError("A holder of this account leaves the group before the date of this expense")


def ensure_member_of_transaction_group(member: SharingGroupMember | None) -> None:
    """A shared expense changes with its group: only an active member of that group edits or deletes it."""
    if member is None or member.status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("This expense is shared with a group you are not an active member of")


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


# --- Closures: periods closed together after the members' transfers --------------------------------------------


@dataclass(frozen=True)
class DeclaredTransfer:
    """A transfer a debtor made outside the application. The amount is free: rounding, part of the debt, overpayment."""
    from_member_id: int
    to_member_id: int
    amount: Decimal


def ensure_can_manage_closures(actor_status: SharingMemberStatus, *, archived: bool) -> None:
    if archived:
        raise ConflictError("Sharing group is archived")
    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can close periods")


def pick_closure_periods(
        open_periods: Iterable[SharingPeriod], period_ids: Collection[int], today: date,
) -> list[SharingPeriod]:
    """
    The periods a closure covers, oldest first. They are the oldest open periods of the group, without a gap (closed
    periods always form a prefix, which keeps `pick_booking_period` right), and each one is over.
    """
    wanted = set(period_ids)
    if not wanted:
        raise InvalidInputError("A closure covers at least one period")

    ordered = sorted(open_periods, key=lambda period: period.starts_on)
    if not wanted <= {period.id for period in ordered}:
        raise ConflictError("Only open periods of the group can be closed")

    covered = ordered[:len(wanted)]
    if {period.id for period in covered} != wanted:
        raise ConflictError("Periods are closed oldest first, without a gap")
    if any(period.ends_on >= today for period in covered):
        raise ConflictError("A period can only be closed once it is over")
    return covered


def build_closure_lines(
        period_lines: Sequence[Mapping[int, BalanceLine]],
        carried_in: Mapping[int, Decimal],
        transfers: Iterable[DeclaredTransfer],
        policy: SharingRemainderPolicy,
) -> list[dict[int, BalanceLine]]:
    """
    Frozen lines of the periods closed together, oldest first. `period_lines` are the live lines of each period
    (paid and due only), `carried_in` what the closed period before the first one carried out.

    The periods form a chain: the residual of each one but the last moves into the next. The transfers belong to
    the last period. Its residual is carried out to the period that follows, or waived, as the policy says.
    Every amount is signed (> 0: the member must receive); residual = net - settled = carried_out + waived.
    """
    if not period_lines:
        raise ValueError("A closure covers at least one period")

    settled: dict[int, Decimal] = {}
    for transfer in transfers:
        settled[transfer.to_member_id] = settled.get(transfer.to_member_id, ZERO) + transfer.amount
        settled[transfer.from_member_id] = settled.get(transfer.from_member_id, ZERO) - transfer.amount

    member_ids = sorted(set(carried_in) | set(settled) | {member_id for lines in period_lines for member_id in lines})
    incoming = {member_id: carried_in.get(member_id, ZERO) for member_id in member_ids}

    closed_periods: list[dict[int, BalanceLine]] = []
    for index, lines in enumerate(period_lines):
        is_last = index == len(period_lines) - 1
        closed: dict[int, BalanceLine] = {}

        for member_id in member_ids:
            live = lines.get(member_id)
            paid = live.paid_amount if live else ZERO
            due = live.due_amount if live else ZERO
            net = paid - due + incoming[member_id]
            settled_amount = settled.get(member_id, ZERO) if is_last else ZERO
            residual = net - settled_amount
            waived = residual if is_last and policy is SharingRemainderPolicy.WAIVE else ZERO

            closed[member_id] = BalanceLine(
                member_id=member_id,
                paid_amount=paid,
                due_amount=due,
                carried_in_amount=incoming[member_id],
                settled_amount=settled_amount,
                net_amount=net,
                carried_out_amount=residual - waived,
                waived_amount=waived,
            )

        closed_periods.append(closed)
        incoming = {member_id: line.carried_out_amount for member_id, line in closed.items()}

    if sum((line.carried_out_amount + line.waived_amount for line in closed_periods[-1].values()), ZERO) != ZERO:
        raise ValueError("The residuals of a closure must add up to zero")

    return closed_periods


def build_lot_residuals(
        period_lines: Sequence[Mapping[int, BalanceLine]],
        carried_in: Mapping[int, Decimal],
        transfers: Iterable[DeclaredTransfer] = (),
) -> dict[int, Decimal]:
    """What each member is owed (> 0) or owes (< 0) after the last period of the lot and the transfers so far."""
    last = build_closure_lines(period_lines, carried_in, transfers, SharingRemainderPolicy.CARRY)[-1]
    return {member_id: line.carried_out_amount for member_id, line in last.items()}


def build_declared_transfers(settlements: Iterable[SharingSettlement]) -> list[DeclaredTransfer]:
    """The transfers a closure counts: every one that was not cancelled, accepted or not."""
    return [
        DeclaredTransfer(settlement.from_member_id, settlement.to_member_id, settlement.amount)
        for settlement in settlements if settlement.status is not SharingSettlementStatus.CANCELLED
    ]


def build_suggested_transfers(residuals: Mapping[int, Decimal]) -> list[DeclaredTransfer]:
    """Greedy and deterministic: the biggest debtor pays the biggest creditor, ties by member id (at most n - 1)."""
    debtors = {member_id: -residual for member_id, residual in residuals.items() if residual < 0}
    creditors = {member_id: residual for member_id, residual in residuals.items() if residual > 0}

    transfers: list[DeclaredTransfer] = []
    while debtors and creditors:
        debtor = min(debtors, key=lambda member_id: (-debtors[member_id], member_id))
        creditor = min(creditors, key=lambda member_id: (-creditors[member_id], member_id))
        amount = min(debtors[debtor], creditors[creditor])
        transfers.append(DeclaredTransfer(debtor, creditor, amount))

        debtors[debtor] -= amount
        creditors[creditor] -= amount
        if debtors[debtor] == ZERO:
            del debtors[debtor]
        if creditors[creditor] == ZERO:
            del creditors[creditor]

    return transfers


def ensure_transfer_direction(residuals: Mapping[int, Decimal], from_member_id: int, to_member_id: int) -> None:
    """A transfer goes from a member who owes to a member who is owed. Its amount stays free."""
    if residuals.get(from_member_id, ZERO) >= ZERO:
        raise ConflictError("Only a member who owes something can declare a transfer")
    if residuals.get(to_member_id, ZERO) <= ZERO:
        raise ConflictError("A transfer goes to a member who is owed something")


def pick_suggested_amount(residuals: Mapping[int, Decimal], from_member_id: int, to_member_id: int) -> Decimal:
    """What the debtor can settle with this creditor: the smaller of what he owes and what the creditor is owed."""
    return min(-residuals[from_member_id], residuals[to_member_id])


def build_carried_in(balances: Iterable[SharingPeriodBalance]) -> dict[int, Decimal]:
    """What a closed period carried out, by member id: it becomes the carried_in of the period that follows."""
    return {balance.member_id: balance.carried_out_amount for balance in balances if balance.carried_out_amount != ZERO}


def pick_previous_period(periods: Iterable[SharingPeriod], period: SharingPeriod) -> SharingPeriod | None:
    """The period that ends the day before `period` starts (the periods of a group are contiguous months)."""
    return next((other for other in periods if other.ends_on == period.starts_on - timedelta(days=1)), None)


def ensure_closure_confirmable(status: SharingClosureStatus) -> None:
    if status is SharingClosureStatus.SUSPENDED:
        raise ConflictError("The closure is suspended: resume it first")
    if status is not SharingClosureStatus.PENDING:
        raise ConflictError("The closure is already decided")


def ensure_closure_resumable(status: SharingClosureStatus) -> None:
    if status is not SharingClosureStatus.SUSPENDED:
        raise ConflictError("Only a suspended closure can be resumed")


def ensure_closure_cancellable(status: SharingClosureStatus) -> None:
    if status not in (SharingClosureStatus.PENDING, SharingClosureStatus.SUSPENDED):
        raise ConflictError("The closure is already decided")


def is_closure_ready(
        active_member_ids: Iterable[int],
        confirmed_member_ids: Iterable[int],
        settlement_statuses: Iterable[SharingSettlementStatus],
) -> bool:
    """Every active member confirmed, and every declared transfer has the account that received it."""
    if not set(active_member_ids) <= set(confirmed_member_ids):
        return False
    return all(
        status is SharingSettlementStatus.AWAITING_CONFIRMATION
        for status in settlement_statuses if status is not SharingSettlementStatus.CANCELLED
    )


def ensure_closure_editable(status: SharingClosureStatus) -> None:
    """Transfers are declared, withdrawn and accepted while the closure is pending."""
    ensure_closure_confirmable(status)


def pick_active_member_by_public_id(members: Iterable[SharingGroupMember], user_public_id: UUID) -> SharingGroupMember:
    member = next((
        member for member in members
        if member.status is SharingMemberStatus.ACTIVE and member.user.public_id == user_public_id
    ), None)
    if member is None:
        raise NotFoundError("Sharing member not found")
    return member


def ensure_transfer_date(transferred_on: date, today: date) -> None:
    """A transfer is declared once it was made: its date is the one on the members' bank accounts."""
    if transferred_on > today:
        raise InvalidInputError("A transfer cannot be dated in the future")


def ensure_transfer_awaiting_account(status: SharingSettlementStatus) -> None:
    if status is not SharingSettlementStatus.REQUESTED:
        raise ConflictError("The transfer was already accepted or cancelled")


def ensure_transfer_receiver(to_member_id: int, actor_member_id: int) -> None:
    if to_member_id != actor_member_id:
        raise ConflictError("Only the member who receives a transfer can accept it")


def ensure_transfer_declarer(from_member_id: int, actor_member_id: int) -> None:
    if from_member_id != actor_member_id:
        raise ConflictError("Only the member who declared a transfer can withdraw it")


def ensure_distinct_accounts(from_account_id: int, to_account_id: int) -> None:
    if from_account_id == to_account_id:
        raise ConflictError("A transfer goes from one account to another")


def build_settlement_label(group_name: str) -> str:
    return f"Settlement – {group_name}"[:120]


def build_settlement_description(periods: Iterable[SharingPeriod]) -> str:
    months = ", ".join(f"{period.starts_on:%Y-%m}" for period in sorted(periods, key=lambda p: p.starts_on))
    return f"Periods {months}"[:255]


# --- Leaving a group: a member leaves after the calendar month of the request ----------------------------------


def build_leaves_on(today: date) -> date:
    """The last day of the month of the request: the member keeps every right until the closure that covers it."""
    return build_period_bounds(today.replace(day=1)).ends_on


def ensure_can_request_leave(
        actor_status: SharingMemberStatus, *, leaves_on: date | None, staying_count: int, archived: bool,
) -> None:
    """`staying_count`: active members other than the actor who are not leaving themselves."""
    if archived:
        raise ConflictError("Sharing group is archived")
    if actor_status is not SharingMemberStatus.ACTIVE:
        raise ConflictError("Only active members can leave")
    if leaves_on is not None:
        raise ConflictError("You are already leaving this group")
    if staying_count < 1:
        raise ConflictError("A group needs at least one member who stays")


def build_start_after_leave(leaves_on: date) -> date:
    """The first day the member no longer takes part in: the rules derived without him start there."""
    return leaves_on + timedelta(days=1)


def ensure_can_cancel_leave(leaves_on: date | None, *, today: date, archived: bool) -> None:
    """Once the month is over the periods that follow already ran without the member: he stays out."""
    if archived:
        raise ConflictError("Sharing group is archived")
    if leaves_on is None:
        raise ConflictError("You are not leaving this group")
    if today > leaves_on:
        raise ConflictError("The month of your leave is over")


def ensure_nothing_blocks_leave(expense_public_ids: Sequence[UUID], income_public_ids: Sequence[UUID]) -> None:
    """Dated after the month of the leave, these transactions would land in periods where the member has no share."""
    if expense_public_ids or income_public_ids:
        raise LeaveBlockedError(
            "Transactions dated after the month of the leave are still shared with the group",
            expense_public_ids=expense_public_ids, income_public_ids=income_public_ids,
        )


def ensure_income_not_after_leave(leaves_on: date | None, booked_on: date) -> None:
    """A leaving member has no share in the periods that follow his leave: an income there would count for nothing."""
    if leaves_on is not None and booked_on > leaves_on:
        raise ConflictError("You are leaving before the period of this income")


def ensure_valid_successor(
        *, actor: SharingGroupMember, actor_is_creator: bool, requested: bool, successor: SharingGroupMember | None,
) -> None:
    """
    The creator hands the group over when leaving; nobody else names a successor. `successor` is None when the
    requested user is not a member of the group.
    """
    if not actor_is_creator:
        if requested:
            raise InvalidInputError("Only the creator names a successor")
        return
    if not requested:
        raise InvalidInputError("The creator must name a successor")
    if (successor is None or successor.id == actor.id or successor.status is not SharingMemberStatus.ACTIVE
            or successor.leaves_on is not None):
        raise InvalidInputError("The successor must be another active member who is not leaving")


def ensure_no_pending_leave(members_leaves_on: Iterable[date | None]) -> None:
    """Rules are one line for several periods: they cannot change while some member leaves in the middle of them."""
    if any(leaves_on is not None for leaves_on in members_leaves_on):
        raise ConflictError("The rules cannot change while a member is leaving")


def build_shares_without_member(
        shares: Iterable[SharingTermsShare], mode: SharingSplitMode, member_id: int,
) -> list[SharingTermsShare]:
    """
    New rows copying `shares` without the member's (a row belongs to one terms). In a manual split the weight of the
    leaver is shared out pro rata among the others, to the cent, so the percents still add up to 100.
    """
    remaining = [share for share in shares if share.member_id != member_id]
    if not remaining:
        raise ValueError("A split needs at least one share")
    if mode is not SharingSplitMode.MANUAL:
        return [SharingTermsShare(member_id=share.member_id, weight=share.weight) for share in remaining]

    weights = {share.member_id: share.weight for share in remaining}
    if sum(weights.values(), ZERO) <= 0:
        raise ConflictError("The remaining members have no weight in this manual split: propose new rules first")
    reshared = allocate_total(Decimal("100"), weights)
    return [SharingTermsShare(member_id=share.member_id, weight=reshared[share.member_id]) for share in remaining]


def remove_member_share(terms: SharingTerms, member_id: int) -> None:
    """
    In place, for rules no period uses yet. The other rows are updated, never replaced: a replaced row of the same
    member would be inserted before the old one is deleted and break the (terms, member) uniqueness.
    """
    if not covers_member(terms, member_id):
        return
    without = build_shares_without_member(terms.shares, terms.split_mode, member_id)
    kept = {share.member_id: share.weight for share in without}
    for share in list(terms.shares):
        if share.member_id == member_id:
            terms.shares.remove(share)
        else:
            share.weight = kept[share.member_id]


def pick_departing_members(members: Iterable[SharingGroupMember], closed_through: date) -> list[SharingGroupMember]:
    """Active members whose leave is due: the closure reached the last day of the month they leave after."""
    return [
        member for member in members
        if member.status is SharingMemberStatus.ACTIVE and member.leaves_on is not None
           and member.leaves_on <= closed_through
    ]


def list_unsettled_departures(
        residuals: Mapping[int, Decimal], departing_member_ids: Iterable[int], policy: SharingRemainderPolicy,
) -> list[int]:
    """
    The departing members a closure cannot let go: with `carry`, what they owe or are owed would follow them past the
    closure, so it must be zero first (after the transfers). `waive` forgives the residuals of everybody.
    """
    if policy is not SharingRemainderPolicy.CARRY:
        return []
    return sorted(member_id for member_id in departing_member_ids if residuals.get(member_id, ZERO) != ZERO)


def is_departure_settled(
        residuals: Mapping[int, Decimal], departing_member_ids: Iterable[int], policy: SharingRemainderPolicy,
) -> bool:
    return not list_unsettled_departures(residuals, departing_member_ids, policy)