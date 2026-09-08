export interface PixelXY {
    x: number
    y: number
}

export type CurveType = 'linear' | 'smooth' | 'step'

/**
 * Builds an SVG path "d" attribute for a series of pixel points.
 * smooth=true uses a Catmull-Rom -> cubic Bézier conversion for a soft curve
 * (no external curve library needed).
 */
export const linePath = (points: PixelXY[], opts: { smooth?: boolean } = {}): string => {
    if (points.length === 0) return ''
    if (points.length === 1) return `M ${points[0].x} ${points[0].y}`

    if (!opts.smooth) {
        return points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`).join(' ')
    }

    const d: string[] = [`M ${points[0].x} ${points[0].y}`]
    for (let i = 0; i < points.length - 1; i++) {
        const p0 = points[i - 1] ?? points[i]
        const p1 = points[i]
        const p2 = points[i + 1]
        const p3 = points[i + 2] ?? p2

        const cp1x = p1.x + (p2.x - p0.x) / 6
        const cp1y = p1.y + (p2.y - p0.y) / 6
        const cp2x = p2.x - (p3.x - p1.x) / 6
        const cp2y = p2.y - (p3.y - p1.y) / 6

        d.push(`C ${cp1x} ${cp1y}, ${cp2x} ${cp2y}, ${p2.x} ${p2.y}`)
    }
    return d.join(' ')
}

/** Same curve as linePath, closed down to a baseline (for area fills under a line). */
export const areaPath = (points: PixelXY[], baselineY: number, opts: { curve?: CurveType } = {}): string => {
    if (points.length === 0) return ''

    const curve = opts.curve ?? 'linear'

    const top = curve === 'step'
        ? stepLinePath(points)
        : linePath(points, {smooth: curve === 'smooth'})
    const first = points[0]
    const last = points[points.length - 1]
    return `${top} L ${last.x} ${baselineY} L ${first.x} ${baselineY} Z`
}


export const stepLinePath = (points: PixelXY[]): string => {
    if (points.length === 0) return ''
    if (points.length === 1) return `M ${points[0].x} ${points[0].y}`

    const d: string[] = [`M ${points[0].x} ${points[0].y}`]

    for (let i = 1; i < points.length; i++) {
        d.push(`H ${points[i].x}`)
        d.push(`V ${points[i].y}`)
    }
    return d.join(' ')
}