from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.params import Locale
from app.api.deps import get_current_user, get_db
from app.models.user import User

from app.schemas.responses.transactions import TransactionListResponse, TransactionSearchResponse
from app.schemas.transaction import TransactionCreate, TransactionOut, TransactionReplace
from app.services import transactions as transaction_service

router = APIRouter(prefix="/api/transactions", tags=["transactions"])


@router.get("", response_model=TransactionListResponse)
def list_user_transactions(
        locale: Locale,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        account: UUID | None = Query(default=None),
        booked_from: date | None = Query(default=None),
        booked_to: date | None = Query(default=None),
        category_group_public_ids: list[UUID] | None = Query(default=None),
        sharing_group: UUID | None = Query(default=None),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return transaction_service.list_transactions(
        db,
        current_user.id,
        locale,
        limit,
        offset,
        account,
        booked_from,
        booked_to,
        category_group_public_ids,
        sharing_group,
    )


@router.get("/search", response_model=TransactionSearchResponse)
def search_user_transactions(
        locale: Locale,
        q: str = Query(..., min_length=1, max_length=120),
        limit: int = Query(default=10, ge=1, le=50),
        offset: int = Query(default=0, ge=0),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return transaction_service.search_transactions(db, current_user.id, q, locale, limit, offset)


@router.post("", response_model=list[TransactionOut], status_code=status.HTTP_201_CREATED)
def add_transaction(
        locale: Locale,
        payload: list[TransactionCreate],
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return transaction_service.create_transactions(
        db,
        current_user.id,
        payload,
        locale,
    )


@router.get("/{public_id}", response_model=TransactionOut)
def retrieve_transaction(
        locale: Locale,
        public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return transaction_service.get_transaction(
        db,
        current_user.id,
        public_id,
        locale,
    )


@router.put("/{public_id}", response_model=TransactionOut)
def edit_transaction(
        locale: Locale,
        public_id: UUID,
        payload: TransactionReplace,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return transaction_service.update_transaction(
        db,
        current_user.id,
        public_id,
        payload,
        locale,
    )


@router.delete("/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_transaction(
        public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    transaction_service.delete_transaction(
        db,
        current_user.id,
        public_id,
    )
