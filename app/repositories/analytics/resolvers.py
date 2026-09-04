from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette import status

from app.models import Account, AccountHolder, Category
from app.repositories.filters import accessible_category


def _resolve_account_filter(db: Session, user_id: int, account_public_id: UUID | None) -> int | None:
    """
    Returns the internal account id to filter on, or None for "no filter".
    404s on a public_id the user does not hold, so a typo's filter doesn't
    silently return unfiltered results.
    """
    if account_public_id is None:
        return None

    account_id = db.scalar(
        select(Account.id)
        .join(Account.holders)
        .where(Account.public_id == account_public_id, AccountHolder.user_id == user_id)
    )

    if account_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account not found")
    return account_id


def _resolve_requested_categories(db: Session, user_id: int, category_public_ids: list[UUID] | None) -> list[Category]:
    """
    Validates the explicit category filter (system or user's own).
    Used both to filter the aggregate query and to force zero-total
    categories the user asked for explicitly into the response.
    """
    if not category_public_ids:
        return []

    categories = db.scalars(
        select(Category)
        .where(Category.public_id.in_(category_public_ids))
        .where(accessible_category(user_id))
    ).all()

    missing = set(category_public_ids) - {c.public_id for c in categories}
    if missing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Category not found")

    return list(categories)