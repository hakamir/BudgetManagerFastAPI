from collections.abc import Awaitable, Callable
from typing import cast

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.domain.errors import ConflictError, DomainError, InvalidInputError, NotFoundError, ForbiddenError, \
    LeaveBlockedError

_STATUS_BY_ERROR: dict[type[DomainError], int] = {
    ForbiddenError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    ConflictError: status.HTTP_409_CONFLICT,
    InvalidInputError: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def _handler(status_code: int) -> Callable[[Request, Exception], Awaitable[JSONResponse]]:
    async def handle(_request: Request, exc: Exception) -> JSONResponse:
        # Only registered for DomainError subclasses, whose str() is their detail.
        # Same body shape as HTTPException, so clients see no difference.
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handle


async def _handle_leave_blocked(_request: Request, exc: Exception) -> JSONResponse:
    # Only registered for LeaveBlockedError. The body of any conflict, plus the transactions the client can unlink.
    blocked = cast(LeaveBlockedError, exc)
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "detail": blocked.detail,
            "expense_public_ids": [str(public_id) for public_id in blocked.expense_public_ids],
            "income_public_ids": [str(public_id) for public_id in blocked.income_public_ids],
        },
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Translate domain errors to HTTP. Starlette resolves handlers along the MRO, so subclasses are covered."""
    for error_type, status_code in _STATUS_BY_ERROR.items():
        app.add_exception_handler(error_type, _handler(status_code))
    app.add_exception_handler(LeaveBlockedError, _handle_leave_blocked)  # more specific than ConflictError: wins
