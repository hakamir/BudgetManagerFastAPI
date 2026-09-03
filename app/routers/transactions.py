from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.repositories.transaction import (
    create_transaction,
    delete_transaction,
    get_transaction,
    list_transactions,
    update_transaction
)
from app.repositories.transaction_search import search_transactions
from app.schemas.responses.transactions import TransactionListResponse, TransactionSearchResponse
from app.schemas.transaction import TransactionCreate, TransactionOut, TransactionReplace

router = APIRouter(prefix="/api/transactions", tags=["transactions"])


@router.get("", response_model=TransactionListResponse)
def list_user_transactions(
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        account: UUID | None = Query(default=None),
        booked_from: date | None = Query(default=None),
        booked_to: date | None = Query(default=None),
        category_group_public_ids: list[UUID] | None = Query(default=None),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return list_transactions(
        db,
        current_user.id,
        locale,
        limit,
        offset,
        account,
        booked_from,
        booked_to,
        category_group_public_ids,
    )


@router.get("/search", response_model=TransactionSearchResponse)
def search_user_transactions(
        q: str = Query(..., min_length=1, max_length=120),
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        limit: int = Query(default=10, ge=1, le=50),
        offset: int = Query(default=0, ge=0),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return search_transactions(db, current_user.id, q, locale, limit, offset)


@router.post("", response_model=list[TransactionOut], status_code=status.HTTP_201_CREATED)
def add_transaction(
        payload: list[TransactionCreate],
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return create_transaction(
        db,
        current_user.id,
        payload,
        locale,
    )


@router.get("/{public_id}", response_model=TransactionOut)
def retrieve_transaction(
        public_id: UUID,
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return get_transaction(
        db,
        current_user.id,
        public_id,
        locale,
    )


@router.put("/{public_id}", response_model=TransactionOut)
def edit_transaction(
        public_id: UUID,
        payload: TransactionReplace,
        locale: str = Query(default="en-US", min_length=2, max_length=5),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return update_transaction(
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
    delete_transaction(
        db,
        current_user.id,
        public_id,
    )
