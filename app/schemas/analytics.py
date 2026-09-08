import enum
from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class AnalyticsGranularity(str, enum.Enum):
    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


class CategoryRef(BaseModel):
    public_id: UUID
    name: str


class CategoryGroupRef(BaseModel):
    public_id: UUID
    name: str


class AnalyticsSeriesPoint(BaseModel):
    date: date
    amount: Decimal


class CategoryAnalytics(BaseModel):
    category: CategoryRef
    total: Decimal
    series: list[AnalyticsSeriesPoint]


class CategoryGroupAnalytics(BaseModel):
    public_id: UUID
    name: str
    categories: list[CategoryAnalytics]
