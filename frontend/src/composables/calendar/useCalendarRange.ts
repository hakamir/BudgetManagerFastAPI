export interface CalendarRangeProps {
    range?: boolean
    bookedFrom?: string | null
    bookedTo?: string | null
}

export interface CalendarRangeChangePayload {
    bookedFrom: string | null
    bookedTo: string | null
}

export interface CalendarRangeEmits {
    (e: 'update:bookedFrom', value: string | null): void

    (e: 'update:bookedTo', value: string | null): void

    /**
     * Emit when selection changes definitively:
     *  - fix mode   -> on click
     *  - range mode -> Only when the 2nd bound has just been set
     *  - clear()    -> with { bookedFrom: null, bookedTo: null }
     * Never triggered for the 1st click of a range (still incomplete).
     */
    (e: 'change', payload: CalendarRangeChangePayload): void
}

/**
 * Logic shared by DayCalendar, MonthCalendar and
 * YearCalendar. Common API contract for the 3 components :
 *
 *  - `range = false` : each click sets bookedFrom = bookedTo = clicked key.
 *  - `range = true`  : the 1st click opens a new range (bookedTo = null),
 *                      the 2nd click closes it (reordering if needed).
 *
 * Keys being strings that can be lexically sorted (see calendarKeys.ts),
 * this logic works identically for day, month and year.
 */
export function useCalendarRange(props: CalendarRangeProps, emit: CalendarRangeEmits) {
    /**
     * @returns `true` if the selection is now definitive (and that
     * the caller can therefore close the popover), `false` if a range
     * is still in progress (1st bound set, waiting for the 2nd).
     */
    const pick = (key: string): boolean => {
        if (!props.range) {
            emit('update:bookedFrom', key)
            emit('update:bookedTo', key)
            emit('change', {bookedFrom: key, bookedTo: key})
            return true
        }

        const hasCompleteRange = !!(props.bookedFrom && props.bookedTo)
        const hasNoStart = !props.bookedFrom

        if (hasNoStart || hasCompleteRange) {
            emit('update:bookedFrom', key)
            emit('update:bookedTo', null)
            return false
        }

        // The first bound already exists: we complete the range,
        // reordering if the user clicks before the start point.
        const from = key < props.bookedFrom! ? key : props.bookedFrom!
        const to = key < props.bookedFrom! ? props.bookedFrom! : key

        emit('update:bookedFrom', from)
        emit('update:bookedTo', to)
        emit('change', {bookedFrom: from, bookedTo: to})
        return true
    }

    const clear = () => {
        emit('update:bookedFrom', null)
        emit('update:bookedTo', null)
        emit('change', {bookedFrom: null, bookedTo: null})
    }

    /** A cell is a bound (start or end) of the range / value. */
    const isBoundary = (key: string): boolean =>
        key === props.bookedFrom || key === props.bookedTo

    /**
     * A cell is "in" the range (strictly between the 2 bounds).
     * `hoverKey` allows a visual preview before the 2nd bound is set.
     */
    const isInRange = (key: string, hoverKey: string | null = null): boolean => {
        if (!props.range || !props.bookedFrom) return false
        const to = props.bookedTo ?? hoverKey
        if (!to) return false

        const from = props.bookedFrom < to ? props.bookedFrom : to
        const until = props.bookedFrom < to ? to : props.bookedFrom
        return key > from && key < until
    }

    return {pick, clear, isBoundary, isInRange}
}