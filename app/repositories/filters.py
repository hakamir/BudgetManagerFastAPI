from sqlalchemy import or_, and_

from app.models import CategoryGroup
from app.models.category import CategorySource


def accessible_category_group(user_id: int):
    return or_(
        CategoryGroup.source == CategorySource.SYSTEM,
        and_(
            CategoryGroup.source == CategorySource.USER,
            CategoryGroup.owner_id == user_id
        )
    )
