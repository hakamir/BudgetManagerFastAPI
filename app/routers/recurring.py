from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query, Depends
from sqlalchemy.orm import Session
from starlette import status

from app.api.params import Locale
from app.api.deps import get_db, get_current_user
from app.models import TransactionKind, User
from app.schemas.recurring import RecurringTransactionListResponse, RecurringTransactionRead, \
    RecurringTransactionCreate, RecurringTransactionRevisionRead, RecurringRevisionCorrect, \
    RecurringTransactionStructuralUpdate, RecurringRevisionCreate
from app.services import recurring as recurring_service

router = APIRouter(prefix="/api/recurring", tags=["recurring"])


@router.get("", response_model=RecurringTransactionListResponse)
def list_user_recurring(
        locale: Locale,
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
    return recurring_service.list_recurring(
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
        locale: Locale,
        public_id: UUID,
        payload: RecurringRevisionCreate,
        db=Depends(get_db),
        current_user=Depends(get_current_user),
):
    return recurring_service.create_recurring_revision(db, current_user.id, public_id, payload, locale)


@router.patch("/{public_id}/revisions/{revision_id}", response_model=RecurringTransactionRead)
def correct_user_recurring_revision(
        locale: Locale,
        public_id: UUID,
        revision_id: UUID,
        payload: RecurringRevisionCorrect,
        db=Depends(get_db),
        current_user=Depends(get_current_user),
):
    return recurring_service.correct_recurring_revision(db, current_user.id, public_id, revision_id, payload, locale)


@router.delete("/{public_id}/revisions/{revision_id}", response_model=RecurringTransactionRead)
def delete_user_recurring_revision(
        locale: Locale,
        public_id: UUID,
        revision_id: UUID,
        db=Depends(get_db),
        current_user=Depends(get_current_user),
):
    return recurring_service.delete_recurring_revision(db, current_user.id, public_id, revision_id, locale)


@router.patch("/{public_id}", response_model=RecurringTransactionRead)
def update_user_recurring_structural(
        locale: Locale,
        public_id: UUID,
        payload: RecurringTransactionStructuralUpdate,
        db=Depends(get_db),
        current_user=Depends(get_current_user),
):
    return recurring_service.update_recurring(db, current_user.id, public_id, payload, locale)


@router.get("/{public_id}/revisions", response_model=list[RecurringTransactionRevisionRead])
def list_user_recurring_revisions(
        public_id: UUID,
        db=Depends(get_db),
        current_user=Depends(get_current_user)
):
    return recurring_service.list_recurring_revisions(db=db, user_id=current_user.id, public_id=public_id)


@router.post("", response_model=RecurringTransactionRead, status_code=status.HTTP_201_CREATED)
def add_user_recurring(
        locale: Locale,
        payload: RecurringTransactionCreate,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return recurring_service.create_recurring(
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
    recurring_service.delete_recurring(
        db, current_user.id, public_id, with_transactions=delete_transactions,
    )
