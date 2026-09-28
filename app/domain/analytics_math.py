"""Arithmetic of analytics figures. Undefined ratios are explicit rather than raising."""
from decimal import Decimal

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")


def percentage_change(current: Decimal, previous: Decimal) -> Decimal | None:
    """Variation from `previous` to `current`, in percent. None when `previous` is zero: undefined."""
    if previous == _ZERO:
        return None

    return (current - previous) / previous * _HUNDRED


def share(part: Decimal, total: Decimal) -> Decimal:
    """`part` as a percentage of `total`; zero for an empty total."""
    if total == _ZERO:
        return _ZERO

    return part / total * _HUNDRED


def average(total: Decimal, count: int) -> Decimal:
    """Mean amount per item; zero when there is no item."""
    if count == 0:
        return _ZERO

    return total / Decimal(count)
