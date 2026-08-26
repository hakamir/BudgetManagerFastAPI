from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.repositories.category import get_category_groups, get_category_groups_with_categories, get_group_categories
from app.schemas.category import CategoryItemOut
from app.schemas.responses.category_groups import CategoryGroupsResponse, CategoryGroupsWithCategoriesResponse

router = APIRouter(prefix="/api/category-groups", tags=["categories"])


@router.get("", response_model=CategoryGroupsResponse)
def list_category_groups(
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return get_category_groups(
        db,
        current_user.id,
        locale,
    )


@router.get("/tree", response_model=CategoryGroupsWithCategoriesResponse)
def list_all_categories(
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return get_category_groups_with_categories(
        db,
        current_user.id,
        locale,
    )


@router.get("/{group_public_id}/categories", response_model=list[CategoryItemOut])
def list_group_categories(
        group_public_id: UUID,
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return get_group_categories(
        db,
        current_user.id,
        group_public_id,
        locale,
    )