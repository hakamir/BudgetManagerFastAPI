import pytest

from app.domain.errors import InvalidInputError
from app.domain.transaction_search import MAX_SEARCH_TERMS, SearchTerm, parse_search_terms


@pytest.mark.parametrize(
    ("q", "expected"),
    [
        ("carrefour", [SearchTerm("carrefour", None)]),
        ("carrefour, category:food", [SearchTerm("carrefour", None), SearchTerm("food", "category")]),
        ("  Amount : 42 ", [SearchTerm("42", "amount")]),  # prefix is trimmed and case-insensitive
        ("group:housing", [SearchTerm("housing", "group")]),
        ("unknown:value", [SearchTerm("unknown:value", None)]),  # unknown prefix: free term, colon kept
        ("label:", [SearchTerm("label:", None)]),  # empty value: free term
        ("10:30", [SearchTerm("10:30", None)]),
        (" , ,", []),
    ],
)
def test_parse_search_terms(q, expected):
    assert parse_search_terms(q) == expected


def test_too_many_terms_are_rejected():
    parse_search_terms(", ".join(["x"] * MAX_SEARCH_TERMS))

    with pytest.raises(InvalidInputError):
        parse_search_terms(", ".join(["x"] * (MAX_SEARCH_TERMS + 1)))
