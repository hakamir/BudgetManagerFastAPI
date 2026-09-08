import type {ActiveItem, BarChartMode, BarDatum, ChartSeries, PixelSeries, ScaleType, XValue} from './types'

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

export function buildGroupedBars(
    pxSeries: PixelSeries[],
    yScale: (value: number) => number,
    scaleType: ScaleType,
    barGap: number,
): BarDatum[] {
    if (pxSeries.length === 0) return []

    const positions = computeXPositions(pxSeries, scaleType)
    const groupWidth = computeGroupWidth(pxSeries, scaleType)
    const seriesCount = pxSeries.length
    const barWidth = Math.max(1, (groupWidth - barGap * (seriesCount - 1)) / seriesCount)
    const zeroY = yScale(0)
    const bars: BarDatum[] = []

    pxSeries.forEach((series, seriesIndex) => {
        for (const pixelPoint of series.pixelPoints) {
            const key = xNumericFor(scaleType, pixelPoint.point.x)
            const center = positions.get(key)
            if (center === undefined) continue

            const valueY = yScale(pixelPoint.point.y)
            bars.push({
                series,
                pixelPoint,
                x: center - groupWidth / 2 + seriesIndex * (barWidth + barGap),
                y: Math.min(valueY, zeroY),
                width: barWidth,
                height: Math.abs(zeroY - valueY),
            })
        }
    })

    return bars
}

export function buildStackedBars(
    pxSeries: PixelSeries[],
    yScale: (value: number) => number,
    scaleType: ScaleType,
): BarDatum[] {
    if (pxSeries.length === 0) return []

    const positions = computeXPositions(pxSeries, scaleType)
    const groupWidth = computeGroupWidth(pxSeries, scaleType)
    const totals = new Map<number, number>()
    const bars: BarDatum[] = []

    for (const series of pxSeries) {
        for (const pixelPoint of series.pixelPoints) {
            const key = xNumericFor(scaleType, pixelPoint.point.x)
            const current = totals.get(key) ?? 0
            const next = current + pixelPoint.point.y
            totals.set(key, next)

            const center = positions.get(key)
            if (center === undefined) continue

            const startY = yScale(current)
            const endY = yScale(next)
            bars.push({
                series,
                pixelPoint,
                x: center - groupWidth / 2,
                y: Math.min(startY, endY),
                width: groupWidth,
                height: Math.abs(startY - endY),
            })
        }
    }

    return bars
}

export function buildBars(
    pxSeries: PixelSeries[],
    yScale: (value: number) => number,
    scaleType: ScaleType,
    mode: BarChartMode,
    barGap: number,
): BarDatum[] {
    return mode === 'stacked'
        ? buildStackedBars(pxSeries, yScale, scaleType)
        : buildGroupedBars(pxSeries, yScale, scaleType, barGap)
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