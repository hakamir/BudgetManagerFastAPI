from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories import categories as category_repo
from app.schemas.category import CategoryItemOut
from app.schemas.responses.category_groups import CategoryGroupsResponse, CategoryGroupsWithCategoriesResponse
from app.serializers.categories import serialize_categories, serialize_category_groups, serialize_category_tree


def get_category_groups(db: Session, user_id: int, locale: str) -> CategoryGroupsResponse:
    groups = category_repo.list_accessible_category_groups(db, user_id, *category_repo.GROUP_DISPLAY_OPTIONS)
    return serialize_category_groups(groups, locale)


def get_category_tree(db: Session, user_id: int, locale: str) -> CategoryGroupsWithCategoriesResponse:
    """Every accessible group with its categories."""
    groups = category_repo.list_accessible_category_groups(
        db, user_id, *category_repo.GROUP_DISPLAY_OPTIONS, *category_repo.CATEGORY_DISPLAY_OPTIONS,
    )
    return serialize_category_tree(groups, locale)


def get_group_categories(db: Session, user_id: int, group_public_id: UUID, locale: str) -> list[CategoryItemOut]:
    group = category_repo.get_accessible_category_group(
        db, user_id, group_public_id, *category_repo.CATEGORY_DISPLAY_OPTIONS,
    )
    return serialize_categories(group.categories, locale)
