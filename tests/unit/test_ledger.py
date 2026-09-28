from decimal import Decimal

import pytest

from app.domain.errors import InvalidInputError
from app.domain.ledger import (
    TRANSFER_SIGNS,
    ensure_kind_matches_group_type,
    posting_amounts,
    posting_signs,
    transfer_amounts,
)
from app.models import TransactionKind
from app.models.category import CategoryType


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        (TransactionKind.EXPENSE, (Decimal("-50"), Decimal("50"))),
        (TransactionKind.INCOME, (Decimal("50"), Decimal("-50"))),
    ],
)
def test_posting_amounts(kind, expected):
    assert posting_amounts(kind, Decimal("50")) == expected


@pytest.mark.parametrize(
    ("kind", "expected"),
    [(TransactionKind.EXPENSE, (-1, 1)), (TransactionKind.INCOME, (1, -1))],
)
def test_posting_signs(kind, expected):
    assert posting_signs(kind) == expected


def test_transfer_has_no_category_leg():
    with pytest.raises(ValueError):
        posting_signs(TransactionKind.TRANSFER)

    with pytest.raises(ValueError):
        posting_amounts(TransactionKind.TRANSFER, Decimal("50"))


def test_transfer_amounts():
    assert TRANSFER_SIGNS == (-1, 1)
    assert transfer_amounts(Decimal("30")) == (Decimal("-30"), Decimal("30"))


@pytest.mark.parametrize(
    ("kind", "group_type"),
    [(TransactionKind.EXPENSE, CategoryType.EXPENSE), (TransactionKind.INCOME, CategoryType.INCOME)],
)
def test_kind_matching_group_type_is_accepted(kind, group_type):
    ensure_kind_matches_group_type(kind, group_type)


@pytest.mark.parametrize(
    ("kind", "group_type"),
    [
        (TransactionKind.EXPENSE, CategoryType.INCOME),
        (TransactionKind.INCOME, CategoryType.EXPENSE),
        (TransactionKind.TRANSFER, CategoryType.EXPENSE),
    ],
)
def test_kind_not_matching_group_type_is_rejected(kind, group_type):
    with pytest.raises(InvalidInputError):
        ensure_kind_matches_group_type(kind, group_type)
