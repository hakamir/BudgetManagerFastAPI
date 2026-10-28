from uuid import UUID

from fastapi import APIRouter, Depends, Response, Query
from sqlalchemy.orm import Session
from starlette import status

from app.api.deps import get_db, get_current_user
from app.services.sharing import list_sharing_groups, create_sharing_group, invite_sharing_member, \
    respond_to_invitation, get_sharing_group, propose_sharing_terms, vote_on_sharing_terms, update_income_allocation, \
    list_income_allocations, delete_income_allocation, delete_sharing_group, link_transactions_to_group, \
    unlink_transactions_from_group, create_future_periods, delete_future_period, request_group_leave, cancel_group_leave
from app.models import User
from app.schemas.sharing import SharingGroupOut, SharingGroupWrite, SharingInviteWrite, SharingInvitationOut, \
    SharingInvitationWrite, SharingTermsWrite, SharingTermsVoteWrite, SharingIncomeAllocationOut, \
    SharingIncomeAllocationWrite, SharingTransactionsChangedOut, SharingTransactionsWrite, SharingPeriodsWrite, \
    SharingClosureWrite, SharingClosureOut, SharingTransferAcceptWrite, SharingTransferWrite, SharingLeaveWrite, \
    SharingIncomeAllocationsOut
from app.services.sharing_closures import create_closure, list_closures, confirm_closure, cancel_closure, \
    accept_transfer, withdraw_transfer, declare_transfer, resume_closure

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


@router.get("/groups/{public_id}", response_model=SharingGroupOut)
def get_user_sharing_group(
        public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return get_sharing_group(
        db=db,
        user_id=current_user.id,
        public_id=public_id,
    )


@router.post("/groups", response_model=SharingGroupOut, status_code=status.HTTP_201_CREATED)
def create_user_sharing_groups(
        payload: SharingGroupWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return create_sharing_group(
        db=db,
        user_id=current_user.id,
        payload=payload,
    )


@router.delete("/groups/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user_sharing_group(
        public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> None:
    delete_sharing_group(
        db=db,
        user_id=current_user.id,
        public_id=public_id,
    )


@router.post("/groups/{public_id}/members", response_model=SharingGroupOut, status_code=status.HTTP_201_CREATED)
def invite_user_sharing_member(
        public_id: UUID,
        payload: SharingInviteWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return invite_sharing_member(
        db=db,
        user_id=current_user.id,
        group_public_id=public_id,
        payload=payload,
    )


@router.patch("/groups/{public_id}/members/me", response_model=SharingInvitationOut)
def respond_to_user_sharing_invitation(
        public_id: UUID,
        payload: SharingInvitationWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingInvitationOut:
    return respond_to_invitation(
        db=db,
        user_id=current_user.id,
        group_public_id=public_id,
        payload=payload,
    )


@router.post("/groups/{public_id}/terms", response_model=SharingGroupOut)
def propose_user_sharing_terms(
        public_id: UUID,
        payload: SharingTermsWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user)
) -> SharingGroupOut:
    return propose_sharing_terms(
        db=db,
        user_id=current_user.id,
        group_public_id=public_id,
        payload=payload,
    )


@router.post("/groups/{public_id}/terms/{terms_public_id}/votes", response_model=SharingGroupOut,
             status_code=status.HTTP_201_CREATED)
def vote_user_sharing_terms(
        public_id: UUID,
        terms_public_id: UUID,
        payload: SharingTermsVoteWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return vote_on_sharing_terms(
        db=db,
        user_id=current_user.id,
        group_public_id=public_id,
        terms_public_id=terms_public_id,
        payload=payload,
    )


@router.get("/groups/{public_id}/income-allocations", response_model=SharingIncomeAllocationsOut)
def list_user_income_allocations(
        public_id: UUID,
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        period_public_id: UUID | None = Query(default=None),
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingIncomeAllocationsOut:
    return list_income_allocations(db,
                                   user_id=current_user.id,
                                   group_public_id=public_id,
                                   limit=limit,
                                   offset=offset,
                                   period_public_id=period_public_id)


@router.put("/groups/{public_id}/income-allocations/{transaction_public_id}",
            response_model=SharingIncomeAllocationOut)
def put_user_income_allocation(
        public_id: UUID,
        transaction_public_id: UUID,
        payload: SharingIncomeAllocationWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingIncomeAllocationOut:
    return update_income_allocation(
        db, user_id=current_user.id, group_public_id=public_id,
        transaction_public_id=transaction_public_id, payload=payload,
    )


@router.delete("/groups/{public_id}/income-allocations/{transaction_public_id}",
               status_code=status.HTTP_204_NO_CONTENT)
def remove_user_income_allocation(
        public_id: UUID,
        transaction_public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> None:
    delete_income_allocation(
        db, user_id=current_user.id, group_public_id=public_id, transaction_public_id=transaction_public_id,
    )


@router.post("/groups/{public_id}/transactions", response_model=SharingTransactionsChangedOut)
def link_user_transactions(
        public_id: UUID,
        payload: SharingTransactionsWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingTransactionsChangedOut:
    return link_transactions_to_group(
        db=db, user_id=current_user.id, group_public_id=public_id, payload=payload,
    )


@router.post("/groups/{public_id}/transactions/unlink", response_model=SharingTransactionsChangedOut)
def unlink_user_transactions(
        public_id: UUID,
        payload: SharingTransactionsWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingTransactionsChangedOut:
    return unlink_transactions_from_group(
        db=db, user_id=current_user.id, group_public_id=public_id, payload=payload,
    )


@router.post("/groups/{public_id}/periods", response_model=SharingGroupOut, status_code=status.HTTP_201_CREATED)
def create_user_future_periods(
        public_id: UUID,
        payload: SharingPeriodsWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return create_future_periods(db=db, user_id=current_user.id, group_public_id=public_id, payload=payload)


@router.delete("/groups/{public_id}/periods/{period_public_id}", response_model=SharingGroupOut)
def delete_user_future_period(
        public_id: UUID,
        period_public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return delete_future_period(
        db=db, user_id=current_user.id, group_public_id=public_id, period_public_id=period_public_id,
    )


@router.post("/groups/{public_id}/closures", response_model=SharingGroupOut, status_code=status.HTTP_201_CREATED)
def create_user_closure(
        public_id: UUID,
        payload: SharingClosureWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return create_closure(db=db, user_id=current_user.id, group_public_id=public_id, payload=payload)


@router.get("/groups/{public_id}/closures", response_model=list[SharingClosureOut])
def list_user_closures(
        public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> list[SharingClosureOut]:
    return list_closures(db=db, user_id=current_user.id, group_public_id=public_id)


@router.post(
    "/groups/{public_id}/closures/{closure_public_id}/confirmations",
    response_model=SharingGroupOut, status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_204_NO_CONTENT: {"description": "The closure completed and the caller left the group"}},
)
def confirm_user_closure(
        public_id: UUID,
        closure_public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut | Response:
    out = confirm_closure(
        db=db, user_id=current_user.id, group_public_id=public_id, closure_public_id=closure_public_id,
    )
    return out if out is not None else Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/groups/{public_id}/closures/{closure_public_id}", response_model=SharingGroupOut)
def cancel_user_closure(
        public_id: UUID,
        closure_public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return cancel_closure(
        db=db, user_id=current_user.id, group_public_id=public_id, closure_public_id=closure_public_id,
    )


@router.post(
    "/groups/{public_id}/closures/{closure_public_id}/transfers",
    response_model=SharingGroupOut, status_code=status.HTTP_201_CREATED,
)
def declare_user_transfer(
        public_id: UUID,
        closure_public_id: UUID,
        payload: SharingTransferWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return declare_transfer(
        db=db, user_id=current_user.id, group_public_id=public_id, closure_public_id=closure_public_id,
        payload=payload,
    )


@router.post(
    "/groups/{public_id}/closures/{closure_public_id}/transfers/{transfer_public_id}/accept",
    response_model=SharingGroupOut,
    responses={status.HTTP_204_NO_CONTENT: {"description": "The closure completed and the caller left the group"}},
)
def accept_user_transfer(
        public_id: UUID,
        closure_public_id: UUID,
        transfer_public_id: UUID,
        payload: SharingTransferAcceptWrite,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut | Response:
    out = accept_transfer(
        db=db, user_id=current_user.id, group_public_id=public_id, closure_public_id=closure_public_id,
        transfer_public_id=transfer_public_id, payload=payload,
    )
    return out if out is not None else Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/groups/{public_id}/closures/{closure_public_id}/transfers/{transfer_public_id}",
    response_model=SharingGroupOut,
)
def withdraw_user_transfer(
        public_id: UUID,
        closure_public_id: UUID,
        transfer_public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return withdraw_transfer(
        db=db, user_id=current_user.id, group_public_id=public_id, closure_public_id=closure_public_id,
        transfer_public_id=transfer_public_id,
    )


@router.post("/groups/{public_id}/closures/{closure_public_id}/resume", response_model=SharingGroupOut)
def resume_user_closure(
        public_id: UUID,
        closure_public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return resume_closure(
        db=db, user_id=current_user.id, group_public_id=public_id, closure_public_id=closure_public_id,
    )


@router.post("/groups/{public_id}/leave", response_model=SharingGroupOut)
def request_leave(
        public_id: UUID,
        payload: SharingLeaveWrite | None = None,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return request_group_leave(
        db=db, user_id=current_user.id, group_public_id=public_id, payload=payload or SharingLeaveWrite(),
    )


@router.delete("/groups/{public_id}/leave", response_model=SharingGroupOut)
def cancel_leave(
        public_id: UUID,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
) -> SharingGroupOut:
    return cancel_group_leave(db=db, user_id=current_user.id, group_public_id=public_id)
