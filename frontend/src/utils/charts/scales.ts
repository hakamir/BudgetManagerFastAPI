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

/** Evenly spaced timestamps between two dates, for x-axis labelling. */
export const niceTimeTicks = (min: number, max: number, count = 5): number[] => {
    if (min === max) return [min]
    const step = (max - min) / Math.max(count - 1, 1)
    return Array.from({length: count}, (_, i) => Math.round(min + step * i))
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