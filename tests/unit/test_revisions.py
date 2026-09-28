from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pytest

from app.domain.errors import ConflictError
from app.domain.revisions import (
    ensure_effective_date_available,
    ensure_revision_can_be_deleted,
    initial_revision,
    revision_at,
    sort_revisions,
)


@dataclass(eq=False)
class Rev:
    effective_from: date
    amount: Decimal


JANUARY = Rev(date(2026, 1, 1), Decimal("100"))
APRIL = Rev(date(2026, 4, 1), Decimal("120"))
JULY = Rev(date(2026, 7, 1), Decimal("150"))
UNORDERED = [JULY, JANUARY, APRIL]


def test_sort_revisions():
    assert sort_revisions(UNORDERED) == [JANUARY, APRIL, JULY]


def test_initial_revision():
    assert initial_revision(UNORDERED) is JANUARY


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2025, 12, 1), JANUARY),  # before any revision: the initial one applies
        (date(2026, 1, 1), JANUARY),
        (date(2026, 3, 31), JANUARY),
        (date(2026, 4, 1), APRIL),  # effective_from is inclusive
        (date(2026, 12, 31), JULY),
    ],
)
def test_revision_at(day, expected):
    assert revision_at(UNORDERED, day) is expected


def test_effective_date_must_be_free():
    ensure_effective_date_available(UNORDERED, date(2026, 5, 1))

    with pytest.raises(ConflictError):
        ensure_effective_date_available(UNORDERED, date(2026, 4, 1))


def test_corrected_revision_may_keep_its_own_date():
    ensure_effective_date_available(UNORDERED, date(2026, 4, 1), ignore=APRIL)

    with pytest.raises(ConflictError):
        ensure_effective_date_available(UNORDERED, date(2026, 4, 1), ignore=JULY)


def test_last_revision_cannot_be_deleted():
    ensure_revision_can_be_deleted([JANUARY, APRIL])

    with pytest.raises(ConflictError):
        ensure_revision_can_be_deleted([JANUARY])
