from collections.abc import Iterable, Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy.orm.interfaces import ORMOption

from app.domain.errors import NotFoundError
from app.models import Category
from app.models.category import CategoryGroup
from app.repositories.access import can_access_category, can_access_category_group

# What the category serializers read, loaded upfront.
CATEGORY_DISPLAY_OPTIONS: tuple[ORMOption, ...] = (
    selectinload(CategoryGroup.categories).selectinload(Category.translations),
    selectinload(CategoryGroup.categories).selectinload(Category.icon),
)
GROUP_DISPLAY_OPTIONS: tuple[ORMOption, ...] = (
    selectinload(CategoryGroup.translations),
    selectinload(CategoryGroup.icon),
)


def get_accessible_category(db: Session, user_id: int, public_id: UUID) -> Category:
    """A category the user may book against -- system, or one of their own. Its group is loaded."""
    category = db.scalar(
        select(Category)
        .options(joinedload(Category.group))
        .where(Category.public_id == public_id, can_access_category(user_id))
    )

    if category is None:
        raise NotFoundError("Category not found")

    return category


def get_accessible_categories(db: Session, user_id: int, public_ids: Iterable[UUID]) -> dict[UUID, Category]:
    """get_accessible_category for a batch, in one query: one missing or inaccessible category rejects them all."""
    wanted = set(public_ids)
    if not wanted:
        return {}

    categories = db.scalars(
        select(Category)
        .options(joinedload(Category.group))
        .where(Category.public_id.in_(wanted), can_access_category(user_id))
    ).all()

    if len(categories) != len(wanted):
        raise NotFoundError("Category not found")

    return {category.public_id: category for category in categories}


def get_accessible_category_group(db: Session, user_id: int, public_id: UUID, *options: ORMOption) -> CategoryGroup:
    group = db.scalar(
        select(CategoryGroup)
        .where(CategoryGroup.public_id == public_id, can_access_category_group(user_id))
        .options(*options)
    )

    if group is None:
        raise NotFoundError("Category group not found")

    return group


def list_accessible_category_groups(db: Session, user_id: int, *options: ORMOption) -> Sequence[CategoryGroup]:
    return db.scalars(
        select(CategoryGroup)
        .where(can_access_category_group(user_id))
        .options(*options)
        .order_by(CategoryGroup.type, CategoryGroup.id)
    ).all()
