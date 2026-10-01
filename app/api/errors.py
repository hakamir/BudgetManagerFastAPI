from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.domain.errors import ConflictError, DomainError, InvalidInputError, NotFoundError, ForbiddenError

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


def register_exception_handlers(app: FastAPI) -> None:
    """Translate domain errors to HTTP. Starlette resolves handlers along the MRO, so subclasses are covered."""
    for error_type, status_code in _STATUS_BY_ERROR.items():
        app.add_exception_handler(error_type, _handler(status_code))
