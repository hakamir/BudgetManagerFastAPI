from decimal import Decimal

import pytest

from app.domain.analytics_math import average, percentage_change, share


@pytest.mark.parametrize(
    ("current", "previous", "expected"),
    [
        ("150", "100", Decimal("50")),
        ("50", "100", Decimal("-50")),
        ("100", "100", Decimal("0")),
        ("0", "100", Decimal("-100")),
        ("100", "0", None),  # undefined
        ("0", "0", None),
    ],
)
def test_percentage_change(current, previous, expected):
    assert percentage_change(Decimal(current), Decimal(previous)) == expected


@pytest.mark.parametrize(
    ("part", "total", "expected"),
    [("25", "200", Decimal("12.5")), ("200", "200", Decimal("100")), ("0", "200", Decimal("0")), ("0", "0", Decimal("0"))],
)
def test_share(part, total, expected):
    assert share(Decimal(part), Decimal(total)) == expected


@pytest.mark.parametrize(
    ("total", "count", "expected"),
    [("150", 2, Decimal("75")), ("100", 3, Decimal("100") / 3), ("0", 0, Decimal("0"))],
)
def test_average(total, count, expected):
    assert average(Decimal(total), count) == expected
