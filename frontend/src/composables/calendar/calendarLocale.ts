import {getLocale} from "@utils/locale.ts"

/**
 * Region where weeks start on Sunday. Only use in reply if `Intl.Locale.weekInfo` is not available on browser
 */
const SUNDAY_FIRST_REGIONS = ['US', 'CA', 'MX', 'JP', 'IL', 'BR', 'ZA', 'PH', 'KR', 'TW', 'HK']

/**
 * First day of the week for a given locale.
 * @returns 0 (Sunday) or 1 (Monday)
 */
export function getFirstWeekday(locale: string = getLocale()): 0 | 1 {
    try {
        // @ts-expect-error - weekInfo not yet in all TS libs/runtimes
        const weekInfo = new Intl.Locale(locale).weekInfo ?? new Intl.Locale(locale).getWeekInfo?.()
        if (weekInfo?.firstDay) {
            // weekInfo.firstDay : 1 = lundi ... 7 = dimanche
            return weekInfo.firstDay === 7 ? 0 : 1
        }
    } catch {
        // Intl.Locale not supported or locale invalid -> repli ci-dessous
    }

    const region = locale.split('-')[1]?.toUpperCase()
    return region && SUNDAY_FIRST_REGIONS.includes(region) ? 0 : 1
}

/**
 * Labels of the days of the week, ordered according to the first day
 * of the week of the locale (thus never fixed on "Lu, Ma, Me...").
 */
export function getWeekdayLabels(
    locale: string = getLocale(),
    format: 'narrow' | 'short' | 'long' = 'short',
): string[] {
    const formatter = new Intl.DateTimeFormat(locale, {weekday: format})
    const firstWeekday = getFirstWeekday(locale)

    // 7 January 2024 is a Sunday: base known to derive the whole week.
    const reference = new Date(2024, 0, 7)

    return Array.from({length: 7}, (_, i) => {
        const dayOffset = (firstWeekday + i) % 7
        const date = new Date(reference)
        date.setDate(reference.getDate() + dayOffset)
        return formatter.format(date)
    })
}

/**
 * Labels of the months of the year, localized.
 */
export function getMonthLabels(
    locale: string = getLocale(),
    format: 'short' | 'long' = 'long',
): string[] {
    const formatter = new Intl.DateTimeFormat(locale, {month: format})
    return Array.from({length: 12}, (_, i) => formatter.format(new Date(2024, i, 1)))
}

export function formatDisplayDate(date: Date, locale: string = getLocale()): string {
    return date.toLocaleDateString(locale, {day: '2-digit', month: '2-digit', year: 'numeric'})
}

export function formatDisplayMonth(date: Date, locale: string = getLocale()): string {
    const label = date.toLocaleDateString(locale, {month: 'long', year: 'numeric'})
    return label.charAt(0).toUpperCase() + label.slice(1)
}

export function formatDisplayYear(date: Date): string {
    return String(date.getFullYear())
}