from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from app.domain.errors import ConflictError
from app.domain.ledger import ensure_kind_matches_group_type, posting_amounts, transfer_amounts
from app.domain.transaction_search import parse_search_terms
import app.domain.sharing as sharing_domain

from app.models import Account, Category, Posting, Transaction, SharingIncomeAllocation

import app.repositories.transaction_search as search_repo
import app.repositories.transactions as transaction_repo
import app.repositories.accounts as accounts_repo
import app.repositories.categories as categories_repo
import app.repositories.sharing as sharing_repo

from app.schemas.responses.transactions import TransactionListResponse, TransactionSearchResponse
from app.schemas.transaction import (
    TransactionCreate,
    TransactionEntryWrite,
    TransactionOut,
    TransactionReplace,
    TransactionTransferWrite,
)
from app.serializers.transactions import serialize_search_result, serialize_transaction, serialize_transactions


# ---------------------------------------------------------------------------
# Postings
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _References:
    """Accounts and categories named by a batch of payloads, resolved together."""
    accounts: dict[UUID, Account]
    categories: dict[UUID, Category]


@dataclass(frozen=True)
class _SharedBooking:
    group_id: int
    period_id: int | None  # None: the expense waits for the period covering its date
    payer_user_id: int


def _resolve_references(db: Session, user_id: int, items: Iterable[TransactionCreate]) -> _References:
    """
    One query for all the accounts and one for all the categories of the batch,
    instead of two per item. Any inaccessible reference rejects the batch.
    """
    account_ids: set[UUID] = set()
    category_ids: set[UUID] = set()
    for item in items:
        match item:
            case TransactionTransferWrite():
                account_ids |= {item.from_account_public_id, item.to_account_public_id}
            case TransactionEntryWrite():
                account_ids.add(item.account_public_id)
                category_ids.add(item.category_public_id)
            case _:
                raise ValueError(f"Unsupported payload type: {type(item)}")

    return _References(
        accounts=accounts_repo.get_accessible_accounts(db, user_id, account_ids),
        categories=categories_repo.get_accessible_categories(db, user_id, category_ids),
    )


def _resolve_shared_bookings(
        db: Session,
        user_id: int,
        items: Sequence[TransactionCreate],
        references: _References,
        *,
        keep_payer: tuple[int, int] | None = None,
) -> list[_SharedBooking | None]:
    """
    Group, period and payer of each item (None when it is not shared). The groups are locked.
    `keep_payer` = (group id, user id): an edit keeps the payer of a transaction that stays in its group.
    """
    wanted = {
        item.sharing_group_public_id for item in items
        if isinstance(item, TransactionEntryWrite) and item.sharing_group_public_id is not None
    }
    if not wanted:
        return [None] * len(items)

    groups = sharing_repo.get_accessible_sharing_groups(db, user_id, wanted, for_update=True)
    open_periods = sharing_repo.list_open_periods(db, [group.id for group in groups.values()])

    bookings: list[_SharedBooking | None] = []
    for item in items:
        group_public_id = item.sharing_group_public_id if isinstance(item, TransactionEntryWrite) else None
        if group_public_id is None:
            bookings.append(None)
            continue

        group = groups[group_public_id]
        members = {member.user_id: member for member in group.members}
        sharing_domain.ensure_can_book_shared_transaction(members[user_id].status, archived=group.archived_at is not None)
        sharing_domain.ensure_matches_group_currency(item.currency, group.currency)
        account = references.accounts[item.account_public_id]
        sharing_domain.ensure_account_holders_take_part(
            [holder.user_id for holder in account.holders], members, item.booked_on)

        payer_user_id = keep_payer[1] if keep_payer and keep_payer[0] == group.id else user_id
        period = sharing_domain.pick_booking_period(open_periods.get(group.id, []), item.booked_on)
        terms = period.terms if period else sharing_domain.pick_current_terms(group.terms, item.booked_on)
        sharing_domain.ensure_payer_has_share(members[payer_user_id].id, [share.member_id for share in terms.shares])

        bookings.append(_SharedBooking(group.id, period.id if period else None, payer_user_id))
    return bookings


def _ensure_not_a_settlement(transaction: Transaction) -> None:
    """The transfer that records a sharing settlement is part of a closure: it is not edited or deleted on its own."""
    if transaction.sharing_settlement is not None:
        raise ConflictError("A transfer that settles a sharing group cannot be changed")


def _ensure_group_member(db: Session, user_id: int, transaction: Transaction) -> None:
    """
    A holder of a joint account who is not (or no longer) an active member of the group cannot change a shared
    expense of that account, nor take it out of the group by an edit. Read under the lock of the group.
    """
    if transaction.sharing_group_id is None:
        return
    sharing_domain.ensure_member_of_transaction_group(
        sharing_repo.find_group_member(db, transaction.sharing_group_id, user_id))


def _suspend_closures(db: Session, touched: Iterable[tuple[int | None, int | None]]) -> None:
    """
    A write that moves the balances of a period suspends the closure that claimed it. `touched` are the
    (group, period) pairs the write read or wrote; the groups are locked, like for every write on a shared period.
    """
    period_ids_by_group: dict[int, set[int]] = {}
    for group_id, period_id in touched:
        if group_id is not None and period_id is not None:
            period_ids_by_group.setdefault(group_id, set()).add(period_id)
    for group_id, period_ids in period_ids_by_group.items():
        sharing_repo.suspend_pending_closure(db, group_id, period_ids)


def _balance_signature(transaction: Transaction) -> tuple:
    """What moves the balances of a group: where it is booked, by whom, and how much. A label does not."""
    return (
        transaction.sharing_group_id,
        transaction.sharing_period_id,
        transaction.kind,
        tuple(sorted(
            (posting.attributed_to_id or 0, posting.amount)
            for posting in transaction.postings if posting.account_id is not None
        )),
    )


def _groups_of(transaction: Transaction) -> set[int]:
    """The groups a transaction feeds: the one it is shared with, and those its income allocations count in."""
    group_ids = {allocation.group_id for allocation in transaction.sharing_income_allocations}
    if transaction.sharing_group_id is not None:
        group_ids.add(transaction.sharing_group_id)
    return group_ids


def _target_group_ids(db: Session, user_id: int, item: TransactionCreate) -> set[int]:
    """The group an edit books the transaction in (404 if the caller cannot see it). Read only: locked later."""
    if not isinstance(item, TransactionEntryWrite) or item.sharing_group_public_id is None:
        return set()
    groups = sharing_repo.get_accessible_sharing_groups(db, user_id, [item.sharing_group_public_id])
    return {group.id for group in groups.values()}


def _lock_for_write(
        db: Session, user_id: int, transaction: Transaction, target_group_ids: Collection[int] = (),
) -> list[SharingIncomeAllocation]:
    """
    Locks what a write on `transaction` touches in the order every writer follows: the groups by ascending id (its
    own, those its income feeds, the one an edit moves it to), then its row. The allocation and link services do
    the same, so no deadlock is possible and the cap shared by the groups of an income cannot be broken.

    Under the row lock the transaction is read again. If a concurrent write tied it to a group not locked yet, the
    write is refused rather than lock that group out of order. Then refuses the change if the transaction or one
    of its allocations sits in a closed period.
    """
    group_ids = _groups_of(transaction) | set(target_group_ids)
    sharing_repo.lock_sharing_groups(db, group_ids)

    transaction_repo.get_accessible_transactions(db, user_id, [transaction.public_id], for_update=True)
    db.expire(transaction, ["sharing_income_allocations"])
    allocations = list(transaction.sharing_income_allocations)
    for allocation in allocations:
        db.refresh(allocation)
    if not _groups_of(transaction) <= group_ids:
        raise ConflictError("The transaction changed meanwhile: try again")

    period_ids = {allocation.period_id for allocation in allocations if allocation.period_id is not None}
    if transaction.sharing_period_id is not None:
        period_ids.add(transaction.sharing_period_id)
    for status in sharing_repo.load_period_statuses(db, period_ids).values():
        sharing_domain.ensure_sharing_period_open(status)
    return allocations


def _rebook_income_allocations(db: Session, allocations: Sequence[SharingIncomeAllocation], booked_on: date) -> None:
    """The date of an income decides the period of each of its allocations, like an expense."""
    if not allocations:
        return
    open_periods = sharing_repo.list_open_periods(db, {allocation.group_id for allocation in allocations})
    for allocation in allocations:
        period = sharing_domain.pick_booking_period(open_periods.get(allocation.group_id, []), booked_on)
        allocation.period_id = period.id if period else None


def _build_postings(references: _References, item: TransactionCreate, payer_user_id: int | None = None) -> list[Posting]:
    """Dispatches on the payload shape: create and replace share it, so both sign legs the same way."""
    match item:
        case TransactionTransferWrite():
            source = references.accounts[item.from_account_public_id]
            destination = references.accounts[item.to_account_public_id]
            source_amount, destination_amount = transfer_amounts(item.amount)
            return [
                Posting(account_id=source.id, amount=source_amount, currency=item.currency),
                Posting(account_id=destination.id, amount=destination_amount, currency=item.currency),
            ]
        case TransactionEntryWrite():
            category = references.categories[item.category_public_id]
            ensure_kind_matches_group_type(item.kind, category.group.type)
            account = references.accounts[item.account_public_id]
            account_amount, category_amount = posting_amounts(item.kind, item.amount)
            return [
                Posting(category_id=category.id, amount=category_amount, currency=item.currency),
                # The payer of a shared expense is carried by the account leg (single source).
                Posting(account_id=account.id, amount=account_amount, currency=item.currency,
                        attributed_to_id=payer_user_id),
            ]
        case _:
            raise ValueError(f"Unsupported payload type: {type(item)}")


def _replace_postings(
        transaction: Transaction, references: _References, item: TransactionCreate, payer_user_id: int | None,
) -> None:
    """
    kind, amount, account(s) and category define the whole posting set together:
    changing one can change the shape (a transfer has no category posting, an
    expense/income has no counterparty). Rebuilding from scratch avoids
    reasoning about transitions between shapes.
    """
    # Built first: a 422 while building must not leave the transaction without postings.
    postings = _build_postings(references, item, payer_user_id)

    transaction.postings.clear()
    transaction.postings.extend(postings)


# ---------------------------------------------------------------------------
# Use cases
# ---------------------------------------------------------------------------


def list_transactions(
        db: Session,
        user_id: int,
        locale: str,
        limit: int,
        offset: int,
        account: UUID | None = None,
        booked_from: date | None = None,
        booked_to: date | None = None,
        category_group_public_ids: list[UUID] | None = None,
        sharing_group: UUID | None = None,
) -> TransactionListResponse:
    if sharing_group is not None:
        # 404 when the group is missing or the caller is not (or no longer) one of its members.
        sharing_repo.get_accessible_sharing_groups(db, user_id, [sharing_group])

    total, transactions = transaction_repo.load_transaction_page(
        db, user_id, limit, offset,
        account=account, booked_from=booked_from, booked_to=booked_to,
        category_group_public_ids=category_group_public_ids, sharing_group=sharing_group,
    )
    return TransactionListResponse(
        locale=locale, total=total, limit=limit, offset=offset,
        items=serialize_transactions(transactions, locale, viewer_user_id=user_id),
    )


def search_transactions(
        db: Session,
        user_id: int,
        q: str,
        locale: str,
        limit: int,
        offset: int,
) -> TransactionSearchResponse:
    terms = parse_search_terms(q)
    total, page = search_repo.load_search_page(db, user_id, terms, locale, limit, offset) if terms else (0, [])

    return TransactionSearchResponse(
        locale=locale, query=q, total=total, limit=limit, offset=offset,
        items=[serialize_search_result(transaction, locale, matched, user_id) for transaction, matched in page],
    )


def get_transaction(db: Session, user_id: int, public_id: UUID, locale: str) -> TransactionOut:
    return serialize_transaction(
        transaction_repo.get_accessible_transaction(db, user_id, public_id), locale, viewer_user_id=user_id)


def create_transactions(
        db: Session,
        user_id: int,
        payload: list[TransactionCreate],
        locale: str,
) -> list[TransactionOut]:
    """All or nothing: one inaccessible account or category rejects the whole batch."""
    references = _resolve_references(db, user_id, payload)
    bookings = _resolve_shared_bookings(db, user_id, payload, references)
    _suspend_closures(db, [(booking.group_id, booking.period_id) for booking in bookings if booking])
    transactions = [
        Transaction(
            created_by_id=user_id,
            kind=item.kind,
            currency=item.currency,
            label=item.label,
            description=item.description,
            booked_on=item.booked_on,
            sharing_group_id=booking.group_id if booking else None,
            sharing_period_id=booking.period_id if booking else None,
            postings=_build_postings(references, item, booking.payer_user_id if booking else None),
        )
        for item, booking in zip(payload, bookings, strict=True)
    ]

    db.add_all(transactions)
    # Ids read before the commit: once it has expired the objects, each read would reload its row.
    db.flush()
    ids = [transaction.id for transaction in transactions]
    db.commit()

    # One reload of the whole batch, relations included, instead of a refresh per transaction followed by lazy
    # loads during serialization.
    loaded = transaction_repo.load_transactions(db, ids)
    return serialize_transactions([loaded[transaction_id] for transaction_id in ids], locale)


def update_transaction(
        db: Session,
        user_id: int,
        public_id: UUID,
        payload: TransactionReplace,
        locale: str,
) -> TransactionOut:
    """Full replacement (PUT): the payload describes the whole transaction, postings included."""
    transaction = transaction_repo.get_accessible_transaction(db, user_id, public_id)
    _ensure_not_a_settlement(transaction)
    allocations = _lock_for_write(db, user_id, transaction, _target_group_ids(db, user_id, payload))
    _ensure_group_member(db, user_id, transaction)
    sharing_domain.ensure_income_allocations_still_valid(
        payload.kind, payload.amount, [allocation.amount for allocation in allocations],
    )

    before = _balance_signature(transaction)
    touched = [(transaction.sharing_group_id, transaction.sharing_period_id)]
    touched += [(allocation.group_id, allocation.period_id) for allocation in allocations]

    current_payer = next((p.attributed_to_id for p in transaction.postings if p.account_id is not None), None)
    keep_payer = (
        (transaction.sharing_group_id, current_payer)
        if transaction.sharing_group_id is not None and current_payer is not None else None
    )
    references = _resolve_references(db, user_id, [payload])
    booking = _resolve_shared_bookings(db, user_id, [payload], references, keep_payer=keep_payer)[0]

    _replace_postings(transaction, references, payload, booking.payer_user_id if booking else None)
    transaction.kind = payload.kind
    transaction.currency = payload.currency
    transaction.label = payload.label
    transaction.description = payload.description
    transaction.booked_on = payload.booked_on
    transaction.sharing_group_id = booking.group_id if booking else None
    transaction.sharing_period_id = booking.period_id if booking else None
    _rebook_income_allocations(db, allocations, payload.booked_on)

    allocation_periods_moved = touched[1:] != [(a.group_id, a.period_id) for a in allocations]
    if before != _balance_signature(transaction) or allocation_periods_moved:
        touched += [(transaction.sharing_group_id, transaction.sharing_period_id)]
        touched += [(allocation.group_id, allocation.period_id) for allocation in allocations]
        _suspend_closures(db, touched)

    db.commit()
    db.refresh(transaction)
    return serialize_transaction(transaction, locale, viewer_user_id=user_id)


def delete_transaction(db: Session, user_id: int, public_id: UUID) -> None:
    transaction = transaction_repo.get_accessible_transaction(db, user_id, public_id)
    _ensure_not_a_settlement(transaction)
    allocations = _lock_for_write(db, user_id, transaction)
    _ensure_group_member(db, user_id, transaction)
    _suspend_closures(db, [(transaction.sharing_group_id, transaction.sharing_period_id)] + [
        (allocation.group_id, allocation.period_id) for allocation in allocations])
    db.delete(transaction)
    db.commit()
