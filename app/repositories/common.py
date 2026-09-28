from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.account import Account
from app.domain.ledger import ensure_kind_matches_group_type
from app.repositories.access import can_access_account, can_access_category
from app.models.category import Category
from app.models.transaction import TransactionKind


def _resolve_account(db: Session, user_id: int, account_public_id: UUID) -> Account:
    account = db.scalar(
        select(Account).where(Account.public_id == account_public_id, can_access_account(user_id))
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


def _resolve_category(db: Session, user_id: int, category_public_id: UUID, kind: TransactionKind) -> Category:
    """
    Resolves a category the user may actually use -- system, or one of their own --
    whose group type matches the transaction kind.
    """
    category = db.scalar(
        select(Category)
        .options(joinedload(Category.group))
        .where(Category.public_id == category_public_id)
        .where(can_access_category(user_id))
    )
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")

    ensure_kind_matches_group_type(kind, category.group.type)
    return category
