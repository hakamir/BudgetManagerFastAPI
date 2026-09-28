from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.api.params import Locale
from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.services import categories as category_service
from app.schemas.category import CategoryItemOut
from app.schemas.responses.category_groups import CategoryGroupsResponse, CategoryGroupsWithCategoriesResponse

router = APIRouter(prefix="/api/category-groups", tags=["categories"])


@router.get("", response_model=CategoryGroupsResponse)
def list_category_groups(
        locale: Locale,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return category_service.get_category_groups(
        db,
        current_user.id,
        locale,
    )


@router.get("/tree", response_model=CategoryGroupsWithCategoriesResponse)
def list_all_categories(
        locale: Locale,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return category_service.get_category_tree(
        db,
        current_user.id,
        locale,
    )


@router.get("/{group_public_id}/categories", response_model=list[CategoryItemOut])
def list_group_categories(
        locale: Locale,
        group_public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return category_service.get_group_categories(
        db,
        current_user.id,
        group_public_id,
        locale,
    )