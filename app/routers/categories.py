from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.repositories.category import get_category_groups
from app.schemas.category_group import CategoryGroupOut

router = APIRouter(prefix="/api/categories", tags=["categories"])


@router.get("/groups/only", response_model=CategoryGroupOut)
def list_category_groups(
        locale: str = Query(default="en", min_length=2, max_length=5),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return get_category_groups(
        db,
        current_user.id,
        locale,
    )
