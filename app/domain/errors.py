from collections.abc import Sequence
from uuid import UUID


class DomainError(Exception):
    """
    Base class for errors the API reports to its clients.

    `detail` is exposed as is in the response body: it must never leak data the
    user is not allowed to see.
    """

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class ForbiddenError(DomainError):
    """The current user is not allowed to perform the operation."""


class NotFoundError(DomainError):
    """Entity missing or not accessible -- the two are deliberately indistinguishable."""


class ConflictError(DomainError):
    """The current state forbids the operation."""


class InvalidInputError(DomainError):
    """Well-formed input that violates a business rule."""


class LeaveBlockedError(ConflictError):
    """
    A leave cannot be asked while transactions dated after its month are still shared with the group. The ids let
    the client offer to unlink them: expenses the member paid, incomes the member allocated.
    """

    def __init__(self, detail: str, *, expense_public_ids: Sequence[UUID], income_public_ids: Sequence[UUID]):
        super().__init__(detail)
        self.expense_public_ids = list(expense_public_ids)
        self.income_public_ids = list(income_public_ids)
