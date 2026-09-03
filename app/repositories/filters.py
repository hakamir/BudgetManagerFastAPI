from sqlalchemy import or_, and_

from app.models import Account, AccountHolder, Category, CategoryGroup
from app.models.category import CategorySource


def accessible_account(user_id: int):
    """An account is reachable only through its holders, so ownership is a
    membership test rather than a column comparison like the category filters."""
    return Account.holders.any(AccountHolder.user_id == user_id)


def accessible_category_group(user_id: int):
    return or_(
        CategoryGroup.source == CategorySource.SYSTEM,
        and_(
            CategoryGroup.source == CategorySource.USER,
            CategoryGroup.owner_id == user_id
        )
    )


def accessible_category(user_id: int):
    return or_(
        Category.source == CategorySource.SYSTEM,
        and_(
            Category.source == CategorySource.USER,
            Category.owner_id == user_id
        )
    )
