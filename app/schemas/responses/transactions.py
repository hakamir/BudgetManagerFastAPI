from pydantic import BaseModel

from app.schemas.transaction import TransactionOut


class TransactionListResponse(BaseModel):
    locale: str

    # `total` counts every transaction matching the filters, not just the
    # current page -- the client needs it to paginate.
    total: int
    limit: int
    offset: int

    items: list[TransactionOut]
