import api from './axios';
import type {AxiosResponse} from "axios";

export type Granularity = 'day' | 'week' | 'month' | 'year'

// Le backend sérialise decimal.Decimal en string JSON ("875.0000").
// Tous les champs monétaires/pourcentages transitent donc en string.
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
/* Types "Raw" : reflètent EXACTEMENT la réponse JSON du backend       */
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

/* ------------------------------------------------------------------ */
/* Types "Parsed" : utilisés par les composants (numbers)              */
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

/* ------------------------------------------------------------------ */
/* Parsing Raw -> Parsed                                               */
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