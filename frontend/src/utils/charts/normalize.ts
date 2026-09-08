import type {ChartSeries} from './types'
import type {CategoryAnalyticsResponse} from "@api/analytics.ts";


/** Matches the app's existing palette (blue/emerald/orange…) with extra hues for long lists. */
export const DEFAULT_PALETTE = [
    '#2563eb', // blue-600
    '#10b981', // emerald-500
    '#f97316', // orange-500
    '#8b5cf6', // violet-500
    '#ec4899', // pink-500
    '#06b6d4', // cyan-500
    '#f59e0b', // amber-500
    '#ef4444', // red-500
    '#6366f1', // indigo-500
    '#14b8a6', // teal-500
]

/**
 * Converts the `/analytics/categories`-style payload into one ChartSeries per category.
 * Each category's `series` entries become that series' points, sorted chronologically.
 * Accepts `undefined` so it can be called directly on a store ref before the first fetch resolves.
 */
export const normalizeCategorySeries = (
    response: CategoryAnalyticsResponse | undefined | null,
    opts: { palette?: string[], colorOffset?: number } = {}
): ChartSeries[] => {
    if (!response) return []
    const palette = opts.palette ?? DEFAULT_PALETTE
    return response.categories.map((cat, i) => ({
        id: cat.category.public_id,
        label: cat.category.name,
        color: palette[(i + (opts.colorOffset ?? 0)) % palette.length],
        total: cat.total,
        points: [...cat.series]
            .map((p) => ({x: new Date(p.date), y: Number(p.amount), raw: p}))
            .sort((a, b) => (a.x as Date).getTime() - (b.x as Date).getTime()),
    }))
}

/**
 * Optional helper for when you want a single "Total" line instead of one line
 * per category (e.g. a global spend-over-time chart). Buckets every point by
 * day and sums amounts across all categories that fall on that day.
 */
export const toTotalSeries = (
    response: CategoryAnalyticsResponse | undefined | null,
    opts: { color?: string; label?: string } = {},
): ChartSeries => {
    const byDay = new Map<string, number>()
    for (const cat of response?.categories ?? []) {
        for (const p of cat.series) {
            const key = p.date
            byDay.set(key, (byDay.get(key) ?? 0) + Number(p.amount))
        }
    }
    const points = [...byDay.entries()]
        .map(([date, amount]) => ({x: new Date(date), y: amount}))
        .sort((a, b) => (a.x as Date).getTime() - (b.x as Date).getTime())

    return {id: 'total', label: opts.label ?? 'Total', total: 0, color: opts.color ?? DEFAULT_PALETTE[0], points}
}