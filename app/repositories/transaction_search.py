import operator
from dataclasses import dataclass
from functools import reduce

from sqlalchemy import select, or_, func, case, and_, false, String, cast
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.orm import aliased, Session

from app.domain.i18n import FALLBACK_LOCALE
from app.domain.transaction_search import (
    SEARCH_FIELD_AMOUNT,
    SEARCH_FIELD_CATEGORY,
    SEARCH_FIELD_CATEGORY_GROUP,
    SEARCH_FIELD_DATE,
    SEARCH_FIELD_DESCRIPTION,
    SEARCH_FIELD_LABEL,
    SearchTerm,
)
from app.models import Transaction, Category, CategoryGroup, CategoryGroupTranslation, CategoryTranslation, Posting
from app.repositories.access import select_accessible_transaction_ids
from app.repositories.transactions import transaction_load_options
from app.schemas.responses.transactions import SearchMatchField

# Weights for the various fields in the search query.
WEIGHT_LABEL = 1.0
WEIGHT_CATEGORY = 0.8
WEIGHT_CATEGORY_GROUP = 0.6
WEIGHT_DESCRIPTION = 0.5
WEIGHT_AMOUNT = 0.4
WEIGHT_DATE = 0.3

# Ordered once, reused for badge mapping and for column ordering when reading
# rows back -- keeps the field <-> SearchMatchField <-> SQL column mapping in
# a single place instead of six repeated literals.
SEARCH_FIELD_TO_MATCH = {
    SEARCH_FIELD_LABEL: SearchMatchField.LABEL,
    SEARCH_FIELD_DESCRIPTION: SearchMatchField.DESCRIPTION,
    SEARCH_FIELD_CATEGORY: SearchMatchField.CATEGORY,
    SEARCH_FIELD_CATEGORY_GROUP: SearchMatchField.CATEGORY_GROUP,
    SEARCH_FIELD_AMOUNT: SearchMatchField.AMOUNT,
    SEARCH_FIELD_DATE: SearchMatchField.DATE,
}
SEARCH_FIELD_ORDER = list(SEARCH_FIELD_TO_MATCH.keys())


@dataclass
class TermExpressions:
    """SQL expressions produced for a single search term."""
    term_match: ColumnElement
    field_matches: dict[str, ColumnElement]
    score: ColumnElement


@dataclass
class SearchColumns:
    """Searched values of a transaction, joined once and shared by every term."""
    cat_name: ColumnElement
    group_name: ColumnElement
    amount: ColumnElement


def _build_term_expressions(term: SearchTerm, columns: SearchColumns) -> TermExpressions:
    like_term = f"%{term.value}%"
    amount_term = f"%{term.value.replace(',', '.')}%"
    cat_name, group_name, amount_expr = columns.cat_name, columns.group_name, columns.amount

    def _applies_to(search_field: str) -> bool:
        return term.field in (None, search_field)

    field_matches = {
        SEARCH_FIELD_LABEL: Transaction.label.ilike(like_term) if _applies_to(SEARCH_FIELD_LABEL) else false(),
        SEARCH_FIELD_DESCRIPTION: (
            func.coalesce(Transaction.description, "").ilike(like_term)
            if _applies_to(SEARCH_FIELD_DESCRIPTION) else false()
        ),
        # NULL for a transfer (no category posting): ILIKE on NULL Send back NULL, treated as false in a WHERE/CASE.
        # no need for explicit coalescing to false().
        SEARCH_FIELD_CATEGORY: cat_name.ilike(like_term) if _applies_to(SEARCH_FIELD_CATEGORY) else false(),
        SEARCH_FIELD_CATEGORY_GROUP: group_name.ilike(like_term) if _applies_to(SEARCH_FIELD_CATEGORY_GROUP) else false(),
        SEARCH_FIELD_AMOUNT: (
            cast(amount_expr, String).ilike(amount_term) if _applies_to(SEARCH_FIELD_AMOUNT) else false()
        ),
        SEARCH_FIELD_DATE: (
            cast(Transaction.booked_on, String).ilike(like_term) if _applies_to(SEARCH_FIELD_DATE) else false()
        ),
    }

    label_sim = func.similarity(Transaction.label, term.value)
    category_sim = func.similarity(cat_name, term.value)
    group_sim = func.similarity(group_name, term.value)
    description_sim = func.similarity(func.coalesce(Transaction.description, ""), term.value)

    score = (
        case((field_matches[SEARCH_FIELD_LABEL], WEIGHT_LABEL * label_sim), else_=0.0)
        + case((field_matches[SEARCH_FIELD_CATEGORY], WEIGHT_CATEGORY * category_sim), else_=0.0)
        + case((field_matches[SEARCH_FIELD_CATEGORY_GROUP], WEIGHT_CATEGORY_GROUP * group_sim), else_=0.0)
        + case((field_matches[SEARCH_FIELD_DESCRIPTION], WEIGHT_DESCRIPTION * description_sim), else_=0.0)
        + case((field_matches[SEARCH_FIELD_AMOUNT], WEIGHT_AMOUNT), else_=0.0)
        + case((field_matches[SEARCH_FIELD_DATE], WEIGHT_DATE), else_=0.0)
    )

    return TermExpressions(
        term_match=or_(*field_matches.values()),
        field_matches=field_matches,
        score=score,
    )


def _build_search_query(user_id: int, terms: list[SearchTerm], locale: str):
    # MATERIALIZED: the user's transactions are computed first, so the ILIKEs, the similarities and the amount
    # subquery below run on them only. Filtered with the EXISTS predicate instead, the planner evaluated them on the
    # whole table and applied access last (seconds instead of milliseconds on 500k transactions).
    accessible = select_accessible_transaction_ids(user_id).cte("accessible_transaction").prefix_with("MATERIALIZED")

    # The category posting of a transaction (at most one, cf. ck_posting_account_xor_category); NULL for a transfer,
    # which has none. outer join rather than inner: a transfer remains searchable on label/description/amount/date,
    # just without a category/group match.
    category_posting = aliased(Posting, name="category_posting")

    # Joined once whatever the number of terms: every term matches against the same names.
    cat_tr = aliased(CategoryTranslation, name="cat_tr")
    cat_tr_en = aliased(CategoryTranslation, name="cat_tr_en")
    grp_tr = aliased(CategoryGroupTranslation, name="grp_tr")
    grp_tr_en = aliased(CategoryGroupTranslation, name="grp_tr_en")

    columns = SearchColumns(
        cat_name=func.coalesce(cat_tr.name, cat_tr_en.name),
        group_name=func.coalesce(grp_tr.name, grp_tr_en.name),
        # abs(any posting's amount): postings sum to zero in pairs, so any leg's absolute value is the transaction's
        # amount regardless of kind.
        amount=(
            select(func.abs(Posting.amount))
            .where(Posting.transaction_id == Transaction.id)
            .order_by(Posting.id)
            .limit(1)
            .correlate(Transaction)
            .scalar_subquery()
        ),
    )

    query_stmt = (
        select(Transaction.id)
        .join(accessible, accessible.c.transaction_id == Transaction.id)
        .outerjoin(
            category_posting,
            and_(category_posting.transaction_id == Transaction.id, category_posting.category_id.isnot(None)),
        )
        .outerjoin(Category, Category.id == category_posting.category_id)
        .outerjoin(CategoryGroup, CategoryGroup.id == Category.group_id)
        .outerjoin(cat_tr, and_(cat_tr.category_id == Category.id, cat_tr.locale == locale))
        .outerjoin(cat_tr_en, and_(cat_tr_en.category_id == Category.id, cat_tr_en.locale == FALLBACK_LOCALE))
        .outerjoin(grp_tr, and_(grp_tr.group_id == CategoryGroup.id, grp_tr.locale == locale))
        .outerjoin(grp_tr_en, and_(grp_tr_en.group_id == CategoryGroup.id, grp_tr_en.locale == FALLBACK_LOCALE))
    )

    all_terms = [_build_term_expressions(term, columns) for term in terms]

    query_stmt = query_stmt.where(*[t.term_match for t in all_terms])

    score = reduce(operator.add, [t.score for t in all_terms]).label("score")

    return query_stmt, all_terms, score


def _union_match_columns(all_terms: list[TermExpressions]):
    """
    For each search field, OR the match expression across every term -- a
    transaction's badge for a field lights up if ANY term matched it, even
    though terms are AND-ed together for the WHERE clause.
    """
    return [
        or_(*[t.field_matches[search_field] for t in all_terms]).label(f"{search_field}_match")
        for search_field in SEARCH_FIELD_ORDER
    ]


def _extract_matched_fields(row) -> list[SearchMatchField]:
    """Maps a result row's boolean match columns back to badge enums."""
    return [
        SEARCH_FIELD_TO_MATCH[search_field]
        for search_field in SEARCH_FIELD_ORDER
        if getattr(row, f"{search_field}_match")
    ]


def _fetch_transactions_by_id(db: Session, ids: list[int]) -> dict[int, Transaction]:
    if not ids:
        return {}

    transactions = db.scalars(
        select(Transaction).where(Transaction.id.in_(ids)).options(*transaction_load_options())
    ).all()
    return {tx.id: tx for tx in transactions}


def load_search_page(
        db: Session,
        user_id: int,
        terms: list[SearchTerm],
        locale: str,
        limit: int,
        offset: int,
) -> tuple[int, list[tuple[Transaction, list[SearchMatchField]]]]:
    """(total matches, page of (transaction, matched fields)) ordered by relevance. `terms` must not be empty."""
    query_stmt, all_terms, score = _build_search_query(user_id, terms, locale)

    total = db.scalar(select(func.count()).select_from(query_stmt.subquery())) or 0

    page = db.execute(
        query_stmt.add_columns(*_union_match_columns(all_terms), score)
        # Score first so the most relevant results surface first; booked_on
        # and id make the order deterministic across pages.
        .order_by(score.desc(), Transaction.booked_on.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    transactions_by_id = _fetch_transactions_by_id(db, [row.id for row in page])

    # Re-applies the score-based order lost by `IN (...)`.
    return total, [(transactions_by_id[row.id], _extract_matched_fields(row)) for row in page]
