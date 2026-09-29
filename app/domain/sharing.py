from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.models import SharingTerms, SharingTermsStatus, SharingSplitMode, SharingTermsShare, SharingGroup


@dataclass(frozen=True)
class BalanceLine:
    member_id: int
    paid_amount: Decimal
    due_amount: Decimal
    carried_in_amount: Decimal
    settled_amount: Decimal
    net_amount: Decimal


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
        paid_by_member: dict[int, Decimal],
        weights: dict[int, Decimal],
        carried_in: dict[int, Decimal],
        settled_by_member: dict[int, Decimal] | None = None,
) -> dict[int, BalanceLine]:
    settled_by_member = settled_by_member or {}

    member_ids= (
        set(paid_by_member) | set(weights) | set(carried_in) | set(settled_by_member)
    )

    total_paid = sum(paid_by_member.values(), Decimal("0"))

    balances = {}

    for member_id in member_ids:
        paid = paid_by_member.get(member_id, Decimal("0"))
        weight = weights.get(member_id, Decimal("0"))
        carried = carried_in.get(member_id, Decimal("0"))
        settled = settled_by_member.get(member_id, Decimal("0"))

        due = total_paid * weight / Decimal("100")
        net = paid - due + carried

        balances[member_id] = BalanceLine(
            member_id=member_id,
            paid_amount=paid,
            due_amount=due,
            carried_in_amount=carried,
            settled_amount=settled,
            net_amount=net,
        )

    return balances


def build_member_public_ids(group: SharingGroup) -> dict[int, UUID]:
    return {
        member.id: member.user.public_id for member in group.members
    }