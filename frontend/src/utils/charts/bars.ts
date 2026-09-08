import type {ActiveItem, BarChartMode, BarDatum, ChartSeries, PixelSeries, ScaleType, XValue} from './types'
import {addTimeUnit, type TimeUnit} from "@utils/charts/scales.ts";

export function xNumericFor(scaleType: ScaleType, x: XValue): number {
    return scaleType === 'time' ? (x as Date).getTime() : Number(x)
}

/** Pixel x-position of every distinct x value across the given (pixel-space) series. */
export function computeXPositions(pxSeries: PixelSeries[], scaleType: ScaleType): Map<number, number> {
    const positions = new Map<number, number>()
    for (const series of pxSeries) {
        for (const pixelPoint of series.pixelPoints) {
            const key = xNumericFor(scaleType, pixelPoint.point.x)
            if (!positions.has(key)) positions.set(key, pixelPoint.px)
        }
    }
    return positions
}

/**
 * Sensible width for a group of bars at a given x position, based on the
 * smallest gap between consecutive x values — so bars stay proportionate as
 * the chart is zoomed in or out.
 */
export function computeGroupWidth(pxSeries: PixelSeries[], scaleType: ScaleType): number {
    const positions = [...computeXPositions(pxSeries, scaleType).values()].sort((a, b) => a - b)
    if (positions.length < 2) return 40

    let minDistance = Infinity
    for (let i = 1; i < positions.length; i++) {
        const distance = positions[i] - positions[i - 1]
        if (distance > 0) minDistance = Math.min(minDistance, distance)
    }
    if (!isFinite(minDistance)) return 40
    return Math.min(minDistance * 0.8, 80)
}

export function computeBucketWidth(
    pixelPoint: PixelSeries['pixelPoints'][number],
    xScale: (x: XValue) => number,
    xTimeUnit: TimeUnit,
): number {
    const start = pixelPoint.point.x as Date
    const end = addTimeUnit(start, xTimeUnit)

    return Math.max(
        1,
        xScale(end) - xScale(start),
    )
}

export function buildGroupedBars(
    pxSeries: PixelSeries[],
    yScale: (value: number) => number,
    xScale: (x: XValue) => number,
    xTimeUnit: TimeUnit,
    barGap: number,
): BarDatum[] {
    if (pxSeries.length === 0) return []

    const seriesCount = pxSeries.length
    const bars: BarDatum[] = []

    for (const series of pxSeries) {
        for (const pixelPoint of series.pixelPoints) {
            const start = pixelPoint.point.x as Date
            const end = addTimeUnit(start, xTimeUnit)

            const bucketStart = xScale(start)
            const bucketEnd = xScale(end)

            const bucketWidth = Math.max(
                1,
                bucketEnd - bucketStart,
            )

            const groupGap = barGap * (seriesCount - 1)

            const barWidth = Math.max(
                1,
                (bucketWidth - groupGap) / seriesCount,
            )

            const seriesIndex = pxSeries.indexOf(series)

            const valueY = yScale(pixelPoint.point.y)
            const zeroY = yScale(0)

            bars.push({
                series,
                pixelPoint,
                x:
                    bucketStart +
                    seriesIndex * (barWidth + barGap),
                y: Math.min(valueY, zeroY),
                width: barWidth,
                height: Math.abs(zeroY - valueY),
            })
        }
    }

    return bars
}

export function buildStackedBars(
    pxSeries: PixelSeries[],
    yScale: (value: number) => number,
    xScale: (x: XValue) => number,
    xTimeUnit: TimeUnit,
): BarDatum[] {
    if (pxSeries.length === 0) return []

    const totals = new Map<number, number>()
    const bars: BarDatum[] = []

    for (const series of pxSeries) {
        for (const pixelPoint of series.pixelPoints) {
            const key = xNumericFor(
                'time',
                pixelPoint.point.x,
            )

            const current = totals.get(key) ?? 0
            const next = current + pixelPoint.point.y

            totals.set(key, next)

            const start = pixelPoint.point.x as Date
            const end = addTimeUnit(start, xTimeUnit)

            const x = xScale(start)
            const width = Math.max(
                1,
                xScale(end) - x,
            )

            const startY = yScale(current)
            const endY = yScale(next)

            bars.push({
                series,
                pixelPoint,
                x,
                y: Math.min(startY, endY),
                width,
                height: Math.abs(startY - endY),
            })
        }
    }

    return bars
}

export function buildBars(
    pxSeries: PixelSeries[],
    yScale: (value: number) => number,
    xScale: (x: XValue) => number,
    mode: BarChartMode,
    barGap: number,
    xTimeUnit: TimeUnit,
): BarDatum[] {
    return mode === 'stacked'
        ? buildStackedBars(
            pxSeries,
            yScale,
            xScale,
            xTimeUnit,
        )
        : buildGroupedBars(
            pxSeries,
            yScale,
            xScale,
            xTimeUnit,
            barGap,
        )
}

export function isBarActive(bar: BarDatum, activeItems: ActiveItem[], scaleType: ScaleType): boolean {
    const key = xNumericFor(scaleType, bar.pixelPoint.point.x)
    return activeItems.some((item) => item.series.id === bar.series.id && xNumericFor(scaleType, item.point.x) === key)
}

/**
 * Y domain required by a *stacked* bar chart: BaseChart derives its default
 * domain from individual point values, but stacked bars need the domain to
 * cover the summed total at each x position instead.
 */
export function computeStackedYDomain(
    series: ChartSeries[],
    scaleType: ScaleType,
    includeZero: boolean,
): [number, number] | undefined {
    const totals = new Map<number, number>()
    for (const s of series) {
        for (const point of s.points) {
            const key = xNumericFor(scaleType, point.x)
            totals.set(key, (totals.get(key) ?? 0) + point.y)
        }
    }
    if (totals.size === 0) return undefined

    let max = Math.max(...totals.values())
    if (includeZero) max = Math.max(max, 0)
    if (max === 0) max = 1

    return [0, max]
}