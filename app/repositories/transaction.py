from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload, joinedload
from starlette import status

from app.models import Category, Transaction, CategoryGroup, Posting, Account, AccountHolder, TransactionKind
from app.repositories.category import serialize_category
from app.repositories.filters import accessible_category
from app.repositories.account import serialize_account
from app.schemas.transaction import TransactionCreate, TransactionReplace
from models.category import CategoryType
from schemas.transaction import TransactionTransferWrite, TransactionEntryWrite

# A transaction cannot be hidden from its owner just because its category has no
# translation in the requested locale, so the serializer falls back to English.
FALLBACK_LOCALE = "en-US"

# Nullable in the payload only because TransactionUpdate is partial -- an
# explicit null on any of these would hit a NOT NULL constraint.
NON_NULLABLE_FIELDS = ("category_public_id", "amount", "label", "booked_on")


def _category_options():
    return (
        selectinload(Posting.category).selectinload(Category.translations),
        selectinload(Posting.category).selectinload(Category.icon),
        # The direction of the amount lives on the group, not the category.
        selectinload(Posting.category).selectinload(Category.group),
    )


def _serialize(transaction: Transaction, locale: str) -> dict:
    category_posting = next((p for p in transaction.postings if p.category_id is not None), None)
    account_posting = [p for p in transaction.postings if p.account_id is not None]

    if transaction.kind is TransactionKind.TRANSFER:
        # No category posting for transfers. Two legs matter, negative source (debited), positive source (credited).
        source = next(p for p in account_posting if p.amount < 0)
        destination = next(p for p in account_posting if p.amount > 0)

        amount = abs(source.amount)
        account = source.account
        counterparty_account = destination.account
        category = None
    else:
        amount = abs(category_posting.amount)
        account = account_posting[0].account
        counterparty_account = None
        category = serialize_category(category_posting.category, locale, FALLBACK_LOCALE)

    return {
        "public_id": transaction.public_id,
        "kind": transaction.kind,
        "amount": amount,
        "currency": transaction.currency,
        "label": transaction.label,
        "description": transaction.description,
        "booked_on": transaction.booked_on,
        "category": category,
        "account": serialize_account(account),
        "counterparty_account": serialize_account(counterparty_account) if counterparty_account else None,
        "created_at": transaction.created_at,
        "updated_at": transaction.updated_at,
    }


def _get_owned(db: Session, user_id: int, public_id: UUID) -> Transaction | None:
    """
    404 and never 403: someone else's transaction must not be distinguishable
    from one that does not exist.
    """
    transaction = db.scalar(
        select(Transaction)
        .where(Transaction.public_id == public_id)
        .where(Transaction.created_by_id == user_id)
        .options(*_transaction_options())
    )

    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transaction not found",
        )

    return transaction


def _kind_matches_group_type(kind: TransactionKind, group_type: CategoryType) -> bool:
    return (
            (kind == TransactionKind.EXPENSE and group_type == CategoryType.EXPENSE)
            or (kind == TransactionKind.INCOME and group_type == CategoryType.INCOME)
    )


def _resolve_category(db: Session, user_id: int, category_public_id: UUID, kind: TransactionKind) -> Category:
    """
    Resolves a category the user may actually use -- system, or one of their own.
    Also enforces that the category's group type matches the transaction kind:
    without this, a client could book an income against an expense category
    and silently invert every signed amount downstream.
    """
    category = db.scalar(
        select(Category)
        .options(joinedload(Category.group))
        .where(Category.public_id == category_public_id)
        .where(accessible_category(user_id))
    )

    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found",
        )

    if not _kind_matches_group_type(kind, category.group.type):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Transaction kind {kind.value} does not match category group type {category.group.type.value}"
            )
        )

    return category


def _resolve_account(db: Session, user_id: int, account_public_id: UUID) -> Account:
    account = db.scalar(
        select(Account)
        .join(Account.holders)
        .where(
            Account.public_id == account_public_id,
            AccountHolder.user_id == user_id,
        )
    )

    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


def _transaction_options():
    return (
        selectinload(Transaction.postings).joinedload(Posting.account),
        selectinload(Transaction.postings).joinedload(Posting.category).joinedload(Category.group),
        selectinload(Transaction.postings).joinedload(Posting.category).joinedload(Category.translations),
        selectinload(Transaction.postings).joinedload(Posting.category).joinedload(Category.icon),
    )


def _rebuild_postings(db: Session, user_id: int, transaction: Transaction, changes: dict) -> None:
    """
    kind, amount, category, account and counterparty_account define the whole
    posting set together: changing one can change the shape (a transfer has no
    category posting, an expense/income has no counterparty). Rebuilding from
    scratch avoids reasoning about partial transitions between shapes.
    """
    current = _current_posting_state(transaction)

    kind = changes.get("kind", current["kind"])
    amount = changes.get("amount", current["amount"])
    currency = changes.get("currency", transaction.currency)

    transaction.kind = kind
    transaction.currency = currency

    # cascade="all, delete-orphan" on Transaction.postings: clearing the
    # collection deletes the old rows on flush.
    transaction.postings.clear()

    if kind is TransactionKind.TRANSFER:
        account_public_id = changes.get("account_public_id", current["account_public_id"])
        counterparty_public_id = changes.get(
            "counterparty_account_public_id", current["counterparty_account_public_id"]
        )

        if account_public_id is None or counterparty_public_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A transfer requires account_public_id and counterparty_account_public_id",
            )

        source = _resolve_account(db, user_id, account_public_id)
        destination = _resolve_account(db, user_id, counterparty_public_id)

        transaction.postings.append(Posting(account_id=source.id, amount=-amount, currency=currency))
        transaction.postings.append(Posting(account_id=destination.id, amount=amount, currency=currency))
    else:
        account_public_id = changes.get("account_public_id", current["account_public_id"])
        category_public_id = changes.get("category_public_id", current["category_public_id"])

        if account_public_id is None or category_public_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="An expense or income requires account_public_id and category_public_id",
            )

        account = _resolve_account(db, user_id, account_public_id)
        category = _resolve_category(db, user_id, category_public_id)

        transaction.postings.append(Posting(category_id=category.id, amount=amount, currency=currency))
        transaction.postings.append(Posting(account_id=account.id, amount=-amount, currency=currency))


def _current_posting_state(transaction: Transaction) -> dict:
    """Reads the existing postings back into the shape of an incoming payload,
    used as a fallback for fields absent from `changes`."""
    category_posting = next((p for p in transaction.postings if p.category_id is not None), None)
    account_postings = [p for p in transaction.postings if p.account_id is not None]

    if transaction.kind is TransactionKind.TRANSFER:
        source = next(p for p in account_postings if p.amount < 0)
        destination = next(p for p in account_postings if p.amount > 0)
        return {
            "kind": transaction.kind,
            "amount": abs(source.amount),
            "account_public_id": source.account.public_id,
            "counterparty_account_public_id": destination.account.public_id,
            "category_public_id": None,
        }

    return {
        "kind": transaction.kind,
        "amount": abs(category_posting.amount),
        "account_public_id": account_postings[0].account.public_id,
        "category_public_id": category_posting.category.public_id,
        "counterparty_account_public_id": None,
    }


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
) -> dict:
    conditions = [Transaction.created_by_id == user_id]

    if booked_from is not None:
        conditions.append(Transaction.booked_on >= booked_from)

    if booked_to is not None:
        conditions.append(Transaction.booked_on <= booked_to)

    if category_group_public_ids:
        conditions.append(
            select(Posting.id)
            .join(Category, Posting.category_id == Category.id)
            .join(CategoryGroup, Category.group_id == CategoryGroup.id)
            .where(
                Posting.transaction_id == Transaction.id,
                CategoryGroup.public_id.in_(category_group_public_ids),
            )
            .exists()
        )

    if account is not None:
        conditions.append(
            select(Posting.id)
            .join(Account, Posting.account_id == Account.id)
            .where(
                Posting.transaction_id == Transaction.id,
                Account.public_id == account,
            )
            .exists()
        )

    query = select(Transaction).where(*conditions)

    total = db.scalar(select(func.count()).select_from(query.subquery()))

    transactions = db.scalars(
        query
        .options(*_transaction_options())
        .order_by(Transaction.booked_on.desc(), Transaction.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()

    return {
        "locale": locale,
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [_serialize(transaction, locale) for transaction in transactions],
    }


def get_transaction(db: Session, user_id: int, public_id: UUID, locale: str) -> dict:
    return _serialize(_get_owned(db, user_id, public_id), locale)


def _signed_amounts(kind: TransactionKind, amount: Decimal) -> tuple[Decimal, Decimal]:
    """Return account_amount, category_amount"""
    if kind == TransactionKind.INCOME:
        return amount, -amount
    if kind == TransactionKind.EXPENSE:
        return -amount, amount
    raise ValueError(f"Unsupported kind for category posting: {kind}")


def create_transaction(db: Session, user_id: int, payload: list[TransactionCreate], locale: str) -> list[dict]:
    transactions = []

    for item in payload:
        category = _resolve_category(db, user_id, item.category_public_id, item.kind)
        account = _resolve_account(db, user_id, item.account_public_id)

        account_amount, category_amount = _signed_amounts(item.kind, item.amount)

        transaction = Transaction(
            created_by_id=user_id,
            kind=item.kind,
            currency=item.currency,
            label=item.label,
            description=item.description,
            booked_on=item.booked_on,
            postings=[
                Posting(
                    category_id=category.id,
                    amount=category_amount,
                    currency=item.currency
                ),
                Posting(
                    account_id=account.id,
                    amount=account_amount,
                    currency=item.currency
                ),
            ],
        )
        transactions.append(transaction)

        db.add_all(transactions)
        db.commit()

        for transaction in transactions:
            db.refresh(transaction)

    return [_serialize(transaction, locale) for transaction in transactions]


def _build_transaction(db: Session, user_id: int, item: TransactionCreate) -> Transaction:
    match item:
        case TransactionTransferWrite():
            postings = _build_transfer_postings(db, user_id, item)
        case TransactionEntryWrite():
            postings = _build_entry_postings(db, user_id, item)
        case _:
            raise ValueError(f"Unsupported payload type: {type(item)}")

    return Transaction(
        created_by_id=user_id,
        kind=item.kind,
        currency=item.currency,
        label=item.label,
        description=item.description,
        booked_on=item.booked_on,
        postings=postings,
    )


def _build_entry_postings(db: Session, user_id: int, item: TransactionEntryWrite) -> list[Posting]:
    category = _resolve_category(db, user_id, item.category_public_id, item.kind)
    account = _resolve_account(db, user_id, item.account_public_id)
    account_amount, category_amount = _signed_amounts(item.kind, item.amount)

    return [
        Posting(category_id=category.id, amount=category_amount, currency=item.currency),
        Posting(account_id=account.id, amount=account_amount, currency=item.currency),
    ]


def _build_transfer_postings(db: Session, user_id: int, item: TransactionTransferWrite) -> list[Posting]:
    from_account = _resolve_account(db, user_id, item.from_account_public_id)
    to_account = _resolve_account(db, user_id, item.to_account_public_id)

    return [
        Posting(account_id=from_account.id, amount=-item.amount, currency=item.currency),
        Posting(account_id=to_account.id, amount=item.amount, currency=item.currency),
    ]


def _category_posting(transaction: Transaction) -> Posting:
    return next(posting for posting in transaction.postings if posting.category_id is not None)


POSTING_FIELDS = {
    "kind", "amount", "currency",
    "category_public_id", "account_public_id", "counterparty_account_public_id",
}


def update_transaction(
        db: Session,
        user_id: int,
        public_id: UUID,
        payload: TransactionReplace,
        locale: str,
) -> dict:
    transaction = _get_owned(db, user_id, public_id)

    changes = payload.model_dump(exclude_unset=True)

    nulled = [field for field in NON_NULLABLE_FIELDS if field in changes and changes[field] is None]
    if nulled:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"These fields cannot be null: {', '.join(nulled)}",
        )

    if POSTING_FIELDS & changes.keys():
        _rebuild_postings(db, user_id, transaction, changes)

    for field in ("label", "description", "booked_on"):
        if field in changes:
            setattr(transaction, field, changes[field])

    db.commit()
    db.refresh(transaction)

    return _serialize(transaction, locale)


def delete_transaction(db: Session, user_id: int, public_id: UUID) -> None:
    transaction = _get_owned(db, user_id, public_id)

    db.delete(transaction)
    db.commit()
