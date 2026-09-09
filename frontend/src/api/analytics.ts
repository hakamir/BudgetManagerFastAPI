import api from './axios';
import type {AxiosResponse} from "axios";

export type Granularity = 'day' | 'week' | 'month' | 'year'

type DecimalString = string

export interface Series {
    date: string
    amount: number
}

export interface CategoryRef {
    public_id: string
    name: string
}

export interface CategoryGroupRef {
    public_id: string
    name: string
}

export type AnalyticsHighlightType = "largest_category" | "largest_increase" | "largest_decrease"

/* ------------------------------------------------------------------ */
/* Types "Raw"                                                        */
/* ------------------------------------------------------------------ */

export interface AnalyticsComparisonRaw {
    previous_total: DecimalString
    absolute_change: DecimalString
    percentage_change: DecimalString | null
}

export interface AnalyticsHighlightRaw {
    type: AnalyticsHighlightType
    category_group: CategoryGroupRef | null
    category: CategoryRef | null
    amount: DecimalString | null
    comparison: AnalyticsComparisonRaw | null
}

export interface CategoryBreakdownItemRaw {
    category_group: CategoryGroupRef
    total: DecimalString
    percentage: DecimalString
    transaction_count: number
    comparison: AnalyticsComparisonRaw | null
}

export interface DashboardCategoryBreakdownRaw {
    total: DecimalString
    items: CategoryBreakdownItemRaw[]
}

export interface AnalyticsSummaryRaw {
    total: DecimalString
    transaction_count: number
    average_transaction: DecimalString
    median_transaction: DecimalString | null
    comparison: AnalyticsComparisonRaw
}

export interface DashboardOverviewRaw {
    income: AnalyticsSummaryRaw
    expenses: AnalyticsSummaryRaw
    balance: DecimalString
}

export interface AnalyticsPeriod {
    start: string
    end: string
}

export interface DashboardAnalyticsResponseRaw {
    period: AnalyticsPeriod
    overview: DashboardOverviewRaw
    expenses: DashboardCategoryBreakdownRaw
    income: DashboardCategoryBreakdownRaw
    highlights: AnalyticsHighlightRaw[]
}


export interface SeriesPointRaw {
    date: string
    amount: DecimalString
}

export interface PeriodStatsRaw {
    average_period: DecimalString
    median_period: DecimalString | null
    minimum_period: DecimalString
    maximum_period: DecimalString
}

export interface CategoryGroupSummaryRaw {
    total: DecimalString
    transaction_count: number
    average_transaction: DecimalString
    median_transaction: DecimalString | null
    period_stats: PeriodStatsRaw
}

export interface CategoryDetailRaw {
    category: CategoryRef
    total: DecimalString
    percentage: DecimalString
    transaction_count: number
    average_transaction: DecimalString
    median_transaction: DecimalString | null
    comparison: AnalyticsComparisonRaw | null
    series: SeriesPointRaw[]
}

export interface CategoryGroupAnalyticsResponseRaw {
    category_group: CategoryGroupRef
    period: AnalyticsPeriod
    summary: CategoryGroupSummaryRaw
    comparison: AnalyticsComparisonRaw | null
    series: SeriesPointRaw[]
    categories: CategoryDetailRaw[]
}

/* ------------------------------------------------------------------ */
/* Types "Parsed"                                                     */
/* ------------------------------------------------------------------ */

export interface AnalyticsComparison {
    previous_total: number
    absolute_change: number
    percentage_change: number | null
}

export interface AnalyticsHighlight {
    type: AnalyticsHighlightType
    category_group: CategoryGroupRef | null
    category: CategoryRef | null
    amount: number | null
    comparison: AnalyticsComparison | null
}

export interface CategoryBreakdownItem {
    category_group: CategoryGroupRef
    total: number
    percentage: number
    transaction_count: number
    comparison: AnalyticsComparison | null
}

export interface DashboardCategoryBreakdown {
    total: number
    items: CategoryBreakdownItem[]
}

export interface AnalyticsSummary {
    total: number
    transaction_count: number
    average_transaction: number
    median_transaction: number | null
    comparison: AnalyticsComparison
}

export interface DashboardOverview {
    income: AnalyticsSummary
    expenses: AnalyticsSummary
    balance: number
}

export interface DashboardAnalyticsResponse {
    period: AnalyticsPeriod
    overview: DashboardOverview
    expenses: DashboardCategoryBreakdown
    income: DashboardCategoryBreakdown
    highlights: AnalyticsHighlight[]
}

export interface SeriesPoint {
    date: string
    amount: number
}

export interface PeriodStats {
    average_period: number
    median_period: number | null
    minimum_period: number
    maximum_period: number
}

export interface CategoryGroupSummary {
    total: number
    transaction_count: number
    average_transaction: number
    median_transaction: number | null
    period_stats: PeriodStats
}

export interface CategoryDetail {
    category: CategoryRef
    total: number
    percentage: number
    transaction_count: number
    average_transaction: number
    median_transaction: number | null
    comparison: AnalyticsComparison | null
    series: SeriesPoint[]
}

export interface CategoryGroupAnalyticsResponse {
    category_group: CategoryGroupRef
    period: AnalyticsPeriod
    summary: CategoryGroupSummary
    comparison: AnalyticsComparison | null
    series: SeriesPoint[]
    categories: CategoryDetail[]
}

/* ------------------------------------------------------------------ */
/* Parsing Raw -> Parsed                                              */
/* ------------------------------------------------------------------ */

const toNumber = (value: DecimalString): number => Number(value)

const toNumberOrNull = (value: DecimalString | null): number | null =>
    value === null ? null : Number(value)

const parseComparison = (
    raw: AnalyticsComparisonRaw
): AnalyticsComparison => ({
    previous_total: toNumber(raw.previous_total),
    absolute_change: toNumber(raw.absolute_change),
    percentage_change: toNumberOrNull(raw.percentage_change),
})

const parseComparisonOrNull = (
    raw: AnalyticsComparisonRaw | null
): AnalyticsComparison | null =>
    raw === null ? null : parseComparison(raw)

const parseHighlight = (raw: AnalyticsHighlightRaw): AnalyticsHighlight => ({
    type: raw.type,
    category_group: raw.category_group,
    category: raw.category,
    amount: toNumberOrNull(raw.amount),
    comparison: parseComparisonOrNull(raw.comparison),
})

const parseBreakdownItem = (
    raw: CategoryBreakdownItemRaw
): CategoryBreakdownItem => ({
    category_group: raw.category_group,
    total: toNumber(raw.total),
    percentage: toNumber(raw.percentage),
    transaction_count: raw.transaction_count,
    comparison: parseComparisonOrNull(raw.comparison),
})

const parseBreakdown = (
    raw: DashboardCategoryBreakdownRaw
): DashboardCategoryBreakdown => ({
    total: toNumber(raw.total),
    items: raw.items.map(parseBreakdownItem),
})

const parseSummary = (raw: AnalyticsSummaryRaw): AnalyticsSummary => ({
    total: toNumber(raw.total),
    transaction_count: raw.transaction_count,
    average_transaction: toNumber(raw.average_transaction),
    median_transaction: toNumberOrNull(raw.median_transaction),
    comparison: parseComparison(raw.comparison),
})

export const parseDashboardAnalytics = (
    raw: DashboardAnalyticsResponseRaw
): DashboardAnalyticsResponse => ({
    period: raw.period,
    overview: {
        income: parseSummary(raw.overview.income),
        expenses: parseSummary(raw.overview.expenses),
        balance: toNumber(raw.overview.balance),
    },
    expenses: parseBreakdown(raw.expenses),
    income: parseBreakdown(raw.income),
    highlights: raw.highlights.map(parseHighlight),
})

const parseSeriesPoint = (raw: SeriesPointRaw): SeriesPoint => ({
    date: raw.date,
    amount: toNumber(raw.amount),
})

const parsePeriodStats = (raw: PeriodStatsRaw): PeriodStats => ({
    average_period: toNumber(raw.average_period),
    median_period: toNumberOrNull(raw.median_period),
    minimum_period: toNumber(raw.minimum_period),
    maximum_period: toNumber(raw.maximum_period),
})

const parseCategoryGroupSummary = (
    raw: CategoryGroupSummaryRaw
): CategoryGroupSummary => ({
    total: toNumber(raw.total),
    transaction_count: raw.transaction_count,
    average_transaction: toNumber(raw.average_transaction),
    median_transaction: toNumberOrNull(raw.median_transaction),
    period_stats: parsePeriodStats(raw.period_stats),
})

const parseCategoryDetail = (raw: CategoryDetailRaw): CategoryDetail => ({
    category: raw.category,
    total: toNumber(raw.total),
    percentage: toNumber(raw.percentage),
    transaction_count: raw.transaction_count,
    average_transaction: toNumber(raw.average_transaction),
    median_transaction: toNumberOrNull(raw.median_transaction),
    comparison: parseComparisonOrNull(raw.comparison),
    series: raw.series.map(parseSeriesPoint),
})

export const parseCategoryGroupAnalytics = (
    raw: CategoryGroupAnalyticsResponseRaw
): CategoryGroupAnalyticsResponse => ({
    category_group: raw.category_group,
    period: raw.period,
    summary: parseCategoryGroupSummary(raw.summary),
    comparison: parseComparisonOrNull(raw.comparison),
    series: raw.series.map(parseSeriesPoint),
    categories: raw.categories.map(parseCategoryDetail),
})

/* ------------------------------------------------------------------ */
/* API REQUESTS                                                       */
/* ------------------------------------------------------------------ */

export interface DashboardAnalyticsRequestParams {
    booked_from?: string // Format YYYY-MM-DD
    booked_to?: string   // Format YYYY-MM-DD
    locale?: string
    account_public_id?: string | null
}

export const userDashboardAnalyticsRequest = async ({
    booked_from,
    booked_to,
    locale = "en-US",
    account_public_id = null,
}: DashboardAnalyticsRequestParams): Promise<AxiosResponse<DashboardAnalyticsResponseRaw>> => {
    return api.get("/api/analytics/dashboard", {
        params: {
            booked_from,
            booked_to,
            locale,
            account_public_id,
        },
        paramsSerializer: {
            indexes: null,
        }
    })
}

export interface CategoryGroupAnalyticsRequestParams {
    public_id: string
    booked_from: string
    booked_to: string
    granularity?: Granularity
    locale?: string
}

export const categoryGroupAnalyticsRequest = async ({
    public_id,
    booked_from,
    booked_to,
    granularity = "day",
    locale = "en-US",
}: CategoryGroupAnalyticsRequestParams): Promise<AxiosResponse<CategoryGroupAnalyticsResponseRaw>> => {
    return api.get(`/api/analytics/category-groups/${public_id}`, {
        params: {
            booked_from,
            booked_to,
            granularity,
            locale,
        },
        paramsSerializer: {
            indexes: null,
        }
    })
}