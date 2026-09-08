import type {Granularity} from "@api/analytics.ts";

type DateBound = "from" | "to"

const getWeekStart = (date: Date): Date => {
    const day = date.getDay()
    const diff = day === 0 ? -6 : 1 - day

    const result = new Date(date)
    result.setDate(result.getDate() + diff)

    return result
}

const getWeekEnd = (date: Date): Date => {
    const result = getWeekStart(date)
    result.setDate(result.getDate() + 6)

    return result
}

const formatDate = (date: Date): string => {
    const year = date.getFullYear()
    const month = String(date.getMonth() + 1).padStart(2, "0")
    const day = String(date.getDate()).padStart(2, "0")

    return `${year}-${month}-${day}`
}

export const convertDateForGranularity = (value: string | null, target: Granularity, bound: DateBound): string | null => {
    if (!value) return null
    const isEnd = bound === "to"

    switch (target) {
        case "day":
            // YYYY → YYYY-MM-DD
            if (value.length === 4) {
                return isEnd
                    ? `${value}-12-31`
                    : `${value}-01-01`
            }
            // YYYY-MM → YYYY-MM-DD
            if (value.length === 7) {
                if (isEnd) {
                    const [year, month] = value.split("-").map(Number)
                    const lastDay = new Date(year, month, 0).getDate()

                    return `${value}-${String(lastDay).padStart(2, "0")}`
                }
                return `${value}-01`
            }
            return value
        case "week": {
            let date: Date
            // YYYY
            if (value.length === 4) {
                date = new Date(
                    Number(value),
                    isEnd ? 11 : 0,
                    isEnd ? 31 : 1,
                )
            }
            // YYYY-MM
            else if (value.length === 7) {
                const [year, month] = value.split("-").map(Number)
                date = isEnd
                    ? new Date(year, month, 0)
                    : new Date(year, month - 1, 1)
            }
            // YYYY-MM-DD
            else {
                const [year, month, day] = value.split("-").map(Number)
                date = new Date(year, month - 1, day)
            }
            return formatDate(
                isEnd
                    ? getWeekEnd(date)
                    : getWeekStart(date),
            )
        }
        case "month":
            // YYYY → YYYY-MM
            if (value.length === 4) {
                return isEnd
                    ? `${value}-12`
                    : `${value}-01`
            }

            return value.slice(0, 7)

        case "year":
            return value.slice(0, 4)
    }
}