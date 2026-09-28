from decimal import Decimal

import pytest

from app.models import TransactionKind
from app.repositories.common import _signed_amounts


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (TransactionKind.EXPENSE, (Decimal("-50"), Decimal("50"))),
        (TransactionKind.INCOME, (Decimal("50"), Decimal("-50"))),
    ],
)
def test_signed_amounts(kind, expected):
    assert _signed_amounts(kind, Decimal("50")) == expected


def test_signed_amounts_rejects_transfer():
    with pytest.raises(ValueError):
        _signed_amounts(TransactionKind.TRANSFER, Decimal("50"))
