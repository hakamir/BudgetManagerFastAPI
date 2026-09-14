from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models import TransactionKind, User
from app.schemas.recurring import RecurringTransactionListResponse
from app.repositories.recurring import list_recurring

router = APIRouter(prefix="/api/recurrings", tags=["recurrings"])


@router.get("", response_model=RecurringTransactionListResponse)
def list_user_recurring(
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        account: UUID | None = Query(default=None),
        is_active: bool | None = Query(default=None),
        kind: TransactionKind | None = Query(default=None),
        category_group_public_ids: list[UUID] | None = Query(default=None),
        next_run_from: date | None = Query(default=None),
        next_run_to: date | None = Query(default=None),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return list_recurring(
        db=db,
        user_id=current_user.id,
        locale=locale,
        limit=limit,
        offset=offset,
        account=account,
        is_active=is_active,
        kind=kind,
        category_group_public_ids=category_group_public_ids,
        next_run_from=next_run_from,
        next_run_to=next_run_to,
    )
