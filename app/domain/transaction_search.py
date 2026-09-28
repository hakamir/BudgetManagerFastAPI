"""
Search query syntax: comma-separated terms, each optionally prefixed by a field.

    "carrefour, category:food, amount:42"

Terms are AND-ed; an unprefixed term matches any field.
"""
from dataclasses import dataclass

from app.domain.errors import InvalidInputError

MAX_SEARCH_TERMS = 5

SEARCH_FIELD_LABEL = "label"
SEARCH_FIELD_DESCRIPTION = "description"
SEARCH_FIELD_CATEGORY = "category"
SEARCH_FIELD_CATEGORY_GROUP = "group"
SEARCH_FIELD_AMOUNT = "amount"
SEARCH_FIELD_DATE = "date"

SEARCH_FIELDS = (
    SEARCH_FIELD_LABEL, SEARCH_FIELD_DESCRIPTION, SEARCH_FIELD_CATEGORY,
    SEARCH_FIELD_CATEGORY_GROUP, SEARCH_FIELD_AMOUNT, SEARCH_FIELD_DATE,
)


@dataclass(frozen=True)
class SearchTerm:
    value: str
    field: str | None  # None = match all fields


def parse_search_terms(q: str) -> list[SearchTerm]:
    """Empty terms are skipped; raises InvalidInputError beyond MAX_SEARCH_TERMS."""
    parsed = []

    for raw in (t.strip() for t in q.split(",")):
        if not raw:
            continue
        if ":" in raw:
            prefix, _, value = raw.partition(":")
            prefix, value = prefix.strip().lower(), value.strip()
            if prefix in SEARCH_FIELDS and value:
                parsed.append(SearchTerm(value=value, field=prefix))
                continue
        # No prefix recognized (or empty value): treated as a free term,
        # including the ":" original if it was not consumed.
        parsed.append(SearchTerm(value=raw, field=None))

    if len(parsed) > MAX_SEARCH_TERMS:
        raise InvalidInputError(f"Too many search terms (max {MAX_SEARCH_TERMS})")

    return parsed
