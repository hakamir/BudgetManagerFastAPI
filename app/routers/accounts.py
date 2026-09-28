from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.services import accounts as account_service
from app.schemas.account import AccountCreate, AccountOut
from app.models.account import AccountStatus

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
def list_user_accounts(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return account_service.list_accounts(db, current_user.id, status=AccountStatus.ACTIVE)


@router.get("/archived", response_model=list[AccountOut])
def list_user_archived_accounts(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return account_service.list_accounts(db, current_user.id, status=AccountStatus.ARCHIVED)


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def add_account(
        payload: AccountCreate,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return account_service.create_account(db, current_user.id, payload)


@router.delete("/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
        public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    account_service.delete_account(db, current_user.id, public_id)


@router.patch("/{public_id}/archive", status_code=status.HTTP_204_NO_CONTENT)
def archive_account(
        public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    account_service.archive_account(db, current_user.id, public_id)
