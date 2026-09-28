"""
Double-entry rules: how a transaction's amount is split into signed postings.

Posting convention, from the account's point of view:

    expense   account -50    category +50
    income    account +100   category -100
    transfer  source  -30    destination +30

The client always sends a positive amount; the sign is a consequence of `kind`.
"""
from decimal import Decimal

from app.domain.errors import InvalidInputError
from app.models.category import CategoryType
from app.models.transaction import TransactionKind

# (account sign, category sign) for the kinds that book against a category.
_ENTRY_SIGNS: dict[TransactionKind, tuple[int, int]] = {
    TransactionKind.EXPENSE: (-1, 1),
    TransactionKind.INCOME: (1, -1),
}

# (source sign, destination sign).
TRANSFER_SIGNS: tuple[int, int] = (-1, 1)

_GROUP_TYPE_BY_KIND: dict[TransactionKind, CategoryType] = {
    TransactionKind.EXPENSE: CategoryType.EXPENSE,
    TransactionKind.INCOME: CategoryType.INCOME,
}


def posting_signs(kind: TransactionKind) -> tuple[int, int]:
    """Return (account sign, category sign). A transfer has no category leg: use TRANSFER_SIGNS."""
    try:
        return _ENTRY_SIGNS[kind]
    except KeyError:
        raise ValueError(f"Unsupported kind for category posting: {kind}") from None


def posting_amounts(kind: TransactionKind, amount: Decimal) -> tuple[Decimal, Decimal]:
    """Return (account amount, category amount) for a positive `amount`."""
    account_sign, category_sign = posting_signs(kind)
    return account_sign * amount, category_sign * amount


def transfer_amounts(amount: Decimal) -> tuple[Decimal, Decimal]:
    """Return (source amount, destination amount) for a positive `amount`."""
    source_sign, destination_sign = TRANSFER_SIGNS
    return source_sign * amount, destination_sign * amount


def ensure_kind_matches_group_type(kind: TransactionKind, group_type: CategoryType) -> None:
    """
    Without this, a client could book an income against an expense category and
    silently invert every signed amount downstream.
    """
    if _GROUP_TYPE_BY_KIND.get(kind) != group_type:
        raise InvalidInputError(
            f"Transaction kind {kind.value} does not match category group type {group_type.value}"
        )
