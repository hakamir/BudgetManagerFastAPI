from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette import status

from app.models import Account, CategoryGroup
from app.repositories.access import can_access_account, can_access_category_group


def resolve_account_filter(
        db: Session,
        user_id: int,
        account_public_id: UUID | None,
) -> int | None:
    """
    Resolve a public account UUID to its internal ID.

    A supplied but inaccessible account is treated as a 404 instead of being
    silently ignored.
    """
    if account_public_id is None:
        return None

    account_id = db.scalar(
        select(Account.id).where(Account.public_id == account_public_id, can_access_account(user_id))
    )

    if account_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Account not found",
        )

    return account_id


def resolve_category_group(db: Session, user_id: int, category_group_public_id: UUID) -> CategoryGroup:
    group: CategoryGroup | None = db.scalar(
        select(CategoryGroup)
        .where(CategoryGroup.public_id == category_group_public_id, can_access_category_group(user_id))
    )

    if group is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category group not found",
        )

    return group
