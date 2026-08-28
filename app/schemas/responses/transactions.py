import enum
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


class SearchMatchField(str, enum.Enum):
    LABEL = "label"
    DESCRIPTION = "description"
    CATEGORY = "category"
    CATEGORY_GROUP = "category_group"
    AMOUNT = "amount"
    DATE = "date"


class TransactionSearchResultOut(TransactionOut):
    matched_fields: list[SearchMatchField]  # pour afficher les badges


class TransactionSearchResponse(BaseModel):
    locale: str
    query: str
    total: int
    limit: int
    offset: int
    items: list[TransactionSearchResultOut]
