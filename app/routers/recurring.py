from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query, Depends
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_current_user
from app.models import TransactionKind, User
from app.schemas.recurring import RecurringTransactionListResponse, RecurringTransactionRead, \
    RecurringTransactionCreate, RecurringTransactionRevisionRead, RecurringRevisionCorrect, \
    RecurringTransactionStructuralUpdate, RecurringRevisionCreate
from app.repositories.recurring import list_recurring, create_recurring, delete_recurring, \
    list_recurring_revisions, correct_recurring_revision, delete_recurring_revision, update_recurring_structural, create_recurring_revision

router = APIRouter(prefix="/api/recurring", tags=["recurring"])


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


@router.post("/{public_id}/revisions", response_model=RecurringTransactionRead, status_code=status.HTTP_201_CREATED)
def create_user_recurring_revision(
        public_id: UUID,
        payload: RecurringRevisionCreate,
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db=Depends(get_db),
        current_user=Depends(get_current_user),
):
    return create_recurring_revision(db, current_user.id, public_id, payload, locale)


@router.patch("/{public_id}/revisions/{revision_id}", response_model=RecurringTransactionRead)
def correct_user_recurring_revision(
        public_id: UUID,
        revision_id: UUID,
        payload: RecurringRevisionCorrect,
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db=Depends(get_db),
        current_user=Depends(get_current_user),
):
    return correct_recurring_revision(db, current_user.id, public_id, revision_id, payload, locale)


@router.delete("/{public_id}/revisions/{revision_id}", response_model=RecurringTransactionRead)
def delete_user_recurring_revision(
        public_id: UUID,
        revision_id: UUID,
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db=Depends(get_db),
        current_user=Depends(get_current_user),
):
    return delete_recurring_revision(db, current_user.id, public_id, revision_id, locale)


@router.patch("/{public_id}", response_model=RecurringTransactionRead)
def update_user_recurring_structural(
        public_id: UUID,
        payload: RecurringTransactionStructuralUpdate,
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db=Depends(get_db),
        current_user=Depends(get_current_user),
):
    return update_recurring_structural(db, current_user.id, public_id, payload, locale)


@router.get("/{public_id}/revisions", response_model=list[RecurringTransactionRevisionRead])
def list_user_recurring_revisions(
        public_id: UUID,
        db=Depends(get_db),
        current_user=Depends(get_current_user)
):
    return list_recurring_revisions(db=db, user_id=current_user.id, public_id=public_id)


@router.post("", response_model=RecurringTransactionRead, status_code=status.HTTP_201_CREATED)
def add_user_recurring(
        payload: RecurringTransactionCreate,
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return create_recurring(
        db=db,
        user_id=current_user.id,
        payload=payload,
        locale=locale)


@router.delete("/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user_recurring(
        public_id: UUID,
        delete_transactions: bool = Query(default=False),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> None:
    delete_recurring(
        db=db,
        user_id=current_user.id,
        public_id=public_id,
        delete_transactions=delete_transactions,
    )
