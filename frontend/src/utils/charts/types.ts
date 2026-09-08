// Generic, chart-type-agnostic data model.
// Every concrete chart (LineChart, BarChart, Histogram, PieChart…) consumes this shape,
// so a single normalizer can feed all of them.

export type XValue = number | string | Date

export interface ChartPoint {
    x: XValue
    y: number
    /** original source object, kept around for tooltips / click handlers */
    raw?: unknown
}

export interface CategoryAnalyticsChart {
    id: string
    label: string
    series: ChartSeries[]
}

export interface ChartSeries {
    id: string
    label: string
    color?: string
    total: number
    points: ChartPoint[]
}

export type ScaleType = 'linear' | 'time' | 'band'

export interface Margin {
    top: number
    right: number
    bottom: number
    left: number
}

/** A series once resolved to pixel space, produced internally by BaseChart. */
export interface PixelPoint {
    px: number
    py: number
    point: ChartPoint
}

export interface PixelSeries extends Omit<ChartSeries, 'points'> {
    color: string
    points: ChartPoint[]
    pixelPoints: PixelPoint[]
}

export interface ActiveItem {
    series: PixelSeries
    px: number
    py: number
    point: ChartPoint
}

// --- BarChart ---------------------------------------------------------------

export type BarChartMode = 'grouped' | 'stacked'

export interface BarDatum {
    series: PixelSeries
    pixelPoint: PixelPoint
    x: number
    y: number
    width: number
    height: number
}