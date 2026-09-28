import enum
from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

# Defined in the domain, which must not depend on schemas; re-exported for API modules.
from app.domain.periods import AnalyticsGranularity as AnalyticsGranularity


# ============================================================================
# Common
# ============================================================================


class AnalyticsPeriod(BaseModel):
    """A closed calendar period used for an analytics request or response."""
    start: date
    end: date


class AnalyticsComparison(BaseModel):
    """Comparison between the requested period and the previous equivalent period."""
    previous_total: Decimal
    absolute_change: Decimal
    percentage_change: Decimal | None


class AnalyticsSeriesPoint(BaseModel):
    """A single point in a time series."""
    date: date
    amount: Decimal


class AnalyticsPeriodStats(BaseModel):
    """Statistics calculated from aggregated values over the requested periods."""
    average_period: Decimal
    median_period: Decimal | None
    minimum_period: Decimal
    maximum_period: Decimal


class AnalyticsSummary(BaseModel):
    """General transaction statistics for a period."""
    total: Decimal
    transaction_count: int
    average_transaction: Decimal
    median_transaction: Decimal | None
    comparison: AnalyticsComparison


# ============================================================================
# References
# ============================================================================


class CategoryRef(BaseModel):
    """Minimal category representation used by analytics responses."""
    public_id: UUID
    name: str


class CategoryGroupRef(BaseModel):
    """Minimal category-group representation used by analytics responses."""
    public_id: UUID
    name: str


# ============================================================================
# Dashboard
# ============================================================================


class DashboardAnalyticsRequest(BaseModel):
    start: date
    end: date
    account_public_id: UUID | None = None


class DashboardOverview(BaseModel):
    """High-level financial overview of the requested period."""
    income: AnalyticsSummary
    expenses: AnalyticsSummary
    balance: Decimal


class CategoryBreakdownItem(BaseModel):
    """
    Aggregated information for one category group.

    This is intentionally lighter than the detailed category analytics:
    the dashboard does not need time-series data for every category.
    """
    category_group: CategoryGroupRef
    total: Decimal
    percentage: Decimal
    transaction_count: int
    comparison: AnalyticsComparison


class DashboardCategoryBreakdown(BaseModel):
    """Distribution of income or expenses across category groups."""
    total: Decimal
    items: list[CategoryBreakdownItem]


class AnalyticsHighlightType(str, enum.Enum):
    """Fact-based highlights that can be surfaced by the dashboard."""
    LARGEST_CATEGORY = "largest_category"
    LARGEST_INCREASE = "largest_increase"
    LARGEST_DECREASE = "largest_decrease"


class AnalyticsHighlight(BaseModel):
    """
    A notable analytical fact detected by the backend.

    The frontend decides how this information should be presented.
    """
    type: AnalyticsHighlightType
    category_group: CategoryGroupRef | None = None
    category: CategoryRef | None = None
    amount: Decimal | None = None
    comparison: AnalyticsComparison | None = None


class DashboardAnalyticsResponse(BaseModel):
    """Complete response for the main analytics dashboard."""
    period: AnalyticsPeriod
    overview: DashboardOverview
    expenses: DashboardCategoryBreakdown
    income: DashboardCategoryBreakdown
    highlights: list[AnalyticsHighlight]


# ============================================================================
# Category-group detail
# ============================================================================


class CategoryGroupAnalyticsRequest(BaseModel):
    """
    Parameters used to analyze a specific category group.

    Granularity is relevant here because the detailed view exposes a
    time series.
    """
    start: date
    end: date
    granularity: AnalyticsGranularity = AnalyticsGranularity.MONTH
    account_public_id: UUID | None = None


class CategoryAnalyticsSummary(BaseModel):
    """Detailed statistical summary for a category group."""
    total: Decimal
    transaction_count: int
    average_transaction: Decimal
    median_transaction: Decimal | None
    period_stats: AnalyticsPeriodStats


class CategoryAnalyticsDetail(BaseModel):
    """Detailed analytics for one category belonging to a category group."""
    category: CategoryRef
    total: Decimal
    percentage: Decimal
    transaction_count: int
    average_transaction: Decimal
    median_transaction: Decimal | None
    comparison: AnalyticsComparison
    series: list[AnalyticsSeriesPoint]


class CategoryGroupAnalyticsResponse(BaseModel):
    """Detailed analytical response for one category group."""
    category_group: CategoryGroupRef
    period: AnalyticsPeriod
    summary: CategoryAnalyticsSummary
    comparison: AnalyticsComparison
    series: list[AnalyticsSeriesPoint]
    categories: list[CategoryAnalyticsDetail]
