/**
 * Minimal, dependency-free scale math. Deliberately small: BaseChart only
 * needs "domain value -> pixel" for linear/time axes and "category -> band" for
 * future Bar/Histogram charts.
 */

export type ScaleFn = (value: number) => number

export const linearScale = (domain: [number, number], range: [number, number]): ScaleFn => {
    const [d0, d1] = domain
    const [r0, r1] = range
    const span = d1 - d0 || 1
    return (v: number) => r0 + ((v - d0) / span) * (r1 - r0)
}

/** "Nice" round tick values covering [min, max], à la d3.ticks. */
export const niceTicks = (min: number, max: number, count = 5): number[] => {
    if (min === max) {
        min -= 1
        max += 1
    }
    const span = max - min
    const rawStep = span / Math.max(count, 1)
    const magnitude = 10 ** Math.floor(Math.log10(rawStep))
    const residual = rawStep / magnitude

    let step: number
    if (residual >= 7.5) step = 10 * magnitude
    else if (residual >= 3.5) step = 5 * magnitude
    else if (residual >= 1.5) step = 2 * magnitude
    else step = magnitude

    const niceMin = Math.floor(min / step) * step
    const niceMax = Math.ceil(max / step) * step

    const ticks: number[] = []
    for (let v = niceMin; v <= niceMax + step * 0.5; v += step) {
        // avoid floating point artifacts like 0.7000000000000001
        ticks.push(Number(v.toFixed(10)))
    }
    return ticks
}

export type TimeUnit = 'second' | 'minute' | 'hour' | 'day' | 'week' | 'month' | 'year'

interface TimeStep {
    unit: TimeUnit
    multiple: number
}

// Approximate duration in ms, used only to pick the closest step to the target tick count.
const APPROX_MS: Record<TimeUnit, number> = {
    second: 1_000,
    minute: 60_000,
    hour: 3_600_000,
    day: 86_400_000,
    week: 7 * 86_400_000,
    month: 30 * 86_400_000,
    year: 365 * 86_400_000,
}

const TIME_STEPS: TimeStep[] = [
    {unit: 'second', multiple: 1},
    {unit: 'second', multiple: 5},
    {unit: 'second', multiple: 15},
    {unit: 'second', multiple: 30},
    {unit: 'minute', multiple: 1},
    {unit: 'minute', multiple: 5},
    {unit: 'minute', multiple: 15},
    {unit: 'minute', multiple: 30},
    {unit: 'hour', multiple: 1},
    {unit: 'hour', multiple: 3},
    {unit: 'hour', multiple: 6},
    {unit: 'hour', multiple: 12},
    {unit: 'day', multiple: 1},
    {unit: 'day', multiple: 2},
    {unit: 'week', multiple: 1},
    {unit: 'month', multiple: 1},
    {unit: 'month', multiple: 3},
    {unit: 'month', multiple: 6},
    {unit: 'year', multiple: 1},
    {unit: 'year', multiple: 2},
    {unit: 'year', multiple: 5},
    {unit: 'year', multiple: 10},
]

const floorToStep = (date: Date, step: TimeStep): Date => {
    const d = new Date(date)
    switch (step.unit) {
        case 'second':
            d.setMilliseconds(0)
            d.setSeconds(Math.floor(d.getSeconds() / step.multiple) * step.multiple)
            break
        case 'minute':
            d.setSeconds(0, 0)
            d.setMinutes(Math.floor(d.getMinutes() / step.multiple) * step.multiple)
            break
        case 'hour':
            d.setMinutes(0, 0, 0)
            d.setHours(Math.floor(d.getHours() / step.multiple) * step.multiple)
            break
        case 'day':
            d.setHours(0, 0, 0, 0)
            break
        case 'week':
            d.setHours(0, 0, 0, 0)
            d.setDate(d.getDate() - d.getDay()) // back to Sunday
            break
        case 'month':
            d.setHours(0, 0, 0, 0)
            d.setDate(1)
            d.setMonth(Math.floor(d.getMonth() / step.multiple) * step.multiple)
            break
        case 'year':
            d.setHours(0, 0, 0, 0)
            d.setMonth(0, 1)
            d.setFullYear(Math.floor(d.getFullYear() / step.multiple) * step.multiple)
            break
    }
    return d
}

const addStep = (date: Date, step: TimeStep): Date => {
    const d = new Date(date)
    switch (step.unit) {
        case 'second':
            d.setSeconds(d.getSeconds() + step.multiple)
            break
        case 'minute':
            d.setMinutes(d.getMinutes() + step.multiple)
            break
        case 'hour':
            d.setHours(d.getHours() + step.multiple)
            break
        case 'day':
            d.setDate(d.getDate() + step.multiple)
            break
        case 'week':
            d.setDate(d.getDate() + 7 * step.multiple)
            break
        case 'month':
            d.setMonth(d.getMonth() + step.multiple)
            break
        case 'year':
            d.setFullYear(d.getFullYear() + step.multiple)
            break
    }
    return d
}

export interface TimeTick {
    value: number
    unit: TimeUnit
}

/**
 * Calendar-aligned tick timestamps between two dates (à la d3.timeTicks):
 * picks the step (day/week/month/year…) whose count over the visible span is
 * closest to `targetCount`, then snaps ticks to that step's natural boundaries.
 * Naturally adapts as the span shrinks/grows (e.g. on zoom).
 */
export const niceTimeTicks = (min: number, max: number, targetCount = 5): TimeTick[] => {
    if (min === max) return [{value: min, unit: 'day'}]

    const span = max - min
    let best = TIME_STEPS[TIME_STEPS.length - 1]
    let bestDiff = Infinity
    for (const step of TIME_STEPS) {
        const approxCount = span / APPROX_MS[step.unit] / step.multiple
        const diff = Math.abs(approxCount - targetCount)
        if (diff < bestDiff) {
            bestDiff = diff
            best = step
        }
    }

    const ticks: TimeTick[] = []
    let cursor = floorToStep(new Date(min), best)
    let guard = 0
    while (cursor.getTime() <= max && guard < 1000) {
        if (cursor.getTime() >= min) ticks.push({value: cursor.getTime(), unit: best.unit})
        cursor = addStep(cursor, best)
        guard++
    }
    if (ticks.length === 0) ticks.push({value: min, unit: best.unit}, {value: max, unit: best.unit})
    return ticks
}

export interface BandScale {
    scale: (value: string) => number | undefined
    bandwidth: number
}

/** Simplified scaleBand: even slots across the range, with inner/outer padding. */
export const bandScale = (
    domain: string[],
    range: [number, number],
    paddingInner = 0.3,
    paddingOuter = 0.15,
): BandScale => {
    const [r0, r1] = range
    const n = domain.length || 1
    const step = (r1 - r0) / (n - paddingInner + 2 * paddingOuter || 1)
    const bandwidth = step * (1 - paddingInner)
    const positions = new Map<string, number>()
    domain.forEach((key, i) => {
        positions.set(key, r0 + step * (paddingOuter + i) + bandwidth / 2)
    })
    return {
        scale: (value: string) => positions.get(value),
        bandwidth,
    }
}

/** Drops ticks that would render closer than `minGap` px to the previous kept one (avoids overlapping axis labels). */
export const dedupeByPixelGap = <T extends { px: number }>(items: T[], minGap = 56): T[] => {
    const out: T[] = []
    let lastPx = -Infinity
    for (const item of items) {
        if (item.px - lastPx >= minGap) {
            out.push(item)
            lastPx = item.px
        }
    }
    return out
}

/**
 * Drops ticks whose *formatted label* is identical to the previously kept one.
 * Needed because the chosen calendar step can be finer than what a given
 * `xFormat` actually renders (e.g. an hourly step under a day-only formatter) —
 * without this, the same label appears back to back instead of the axis
 * simply thinning out to fewer, distinct labels.
 */
export const dedupeByLabel = <T extends { label: string }>(items: T[]): T[] => {
    const out: T[] = []
    let lastLabel: string | null = null
    for (const item of items) {
        if (item.label !== lastLabel) {
            out.push(item)
            lastLabel = item.label
        }
    }
    return out
}