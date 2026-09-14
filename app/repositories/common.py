from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.account import Account
from app.models.account_holder import AccountHolder
from app.models.category import Category, CategoryType
from app.models.transaction import TransactionKind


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


def _kind_matches_group_type(kind: TransactionKind, group_type: CategoryType) -> bool:
    return (
            (kind == TransactionKind.EXPENSE and group_type == CategoryType.EXPENSE)
            or (kind == TransactionKind.INCOME and group_type == CategoryType.INCOME)
    )


def accessible_category(user_id: int):
    return (Category.owner_id == user_id) | (Category.owner_id.is_(None))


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
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")

    if not _kind_matches_group_type(kind, category.group.type):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Transaction kind {kind.value} does not match category group type {category.group.type.value}"
            ),
        )
    return category


def _signed_amounts(kind: TransactionKind, amount: Decimal) -> tuple[Decimal, Decimal]:
    """Return account_amount, category_amount"""
    if kind == TransactionKind.INCOME:
        return amount, -amount
    if kind == TransactionKind.EXPENSE:
        return -amount, amount
    raise ValueError(f"Unsupported kind for category posting: {kind}")
