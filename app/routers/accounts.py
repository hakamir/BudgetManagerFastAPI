from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.repositories.account import create_account, list_accounts
from app.schemas.account import AccountCreate, AccountOut

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.get("", response_model=list[AccountOut])
def list_user_accounts(
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return list_accounts(db, current_user.id)


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
def add_account(
        payload: AccountCreate,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
):
    return create_account(db, current_user.id, payload)
