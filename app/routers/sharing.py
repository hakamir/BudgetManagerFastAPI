from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.services.sharing import list_sharing_groups
from app.models import User
from app.schemas.sharing import SharingGroupOut

router = APIRouter(prefix="/api/sharing", tags=["sharing"])


@router.get("/groups", response_model=list[SharingGroupOut])
def list_user_sharing_groups(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> list[SharingGroupOut]:
    return list_sharing_groups(
        db=db,
        user_id=current_user.id,
    )
