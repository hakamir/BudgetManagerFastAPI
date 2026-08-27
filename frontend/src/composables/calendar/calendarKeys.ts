/**
 * Each granularity (day / month / year) is represented by a string
 * that can be lexically sorted, which allows `useCalendarRange` to
 * compare range bounds without worrying about the unit used.
 *
 *   day -> "2026-04-15"
 *   month -> "2026-04"
 *   year -> "2026"
 */

const pad = (n: number) => String(n).padStart(2, '0')

export const toDayKey = (d: Date): string =>
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

export const toMonthKey = (d: Date): string =>
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}`

export const toYearKey = (d: Date): string =>
    `${d.getFullYear()}`

export const parseDayKey = (key: string | null | undefined): Date | null => {
    if (!key) return null
    const [y, m, d] = key.split('-').map(Number)
    if (!y || !m || !d) return null
    return new Date(y, m - 1, d)
}

export const parseMonthKey = (key: string | null | undefined): Date | null => {
    if (!key) return null
    const [y, m] = key.split('-').map(Number)
    if (!y || !m) return null
    return new Date(y, m - 1, 1)
}

export const parseYearKey = (key: string | null | undefined): Date | null => {
    if (!key) return null
    const y = Number(key)
    if (!y) return null
    return new Date(y, 0, 1)
}