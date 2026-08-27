import {onBeforeUnmount, onMounted, ref} from 'vue'

/**
 * Detects a "coarse" pointer (touch) via `(pointer: coarse)`. Serves as a base for a potential fallback to the native
 * system input (`<input type="date">`) on mobile for DayCalendar in simple mode.
 *
 * Not connected by default: see README.md, section "Responsive / mobile" for the discussion on why this is relevant
 * only in day and fixed mode.
 */
export function useCoarsePointer() {
    const isCoarse = ref(false)
    let mql: MediaQueryList | null = null

    const update = () => {
        isCoarse.value = mql?.matches ?? false
    }

    onMounted(() => {
        mql = window.matchMedia('(pointer: coarse)')
        update()
        mql.addEventListener('change', update)
    })

    onBeforeUnmount(() => {
        mql?.removeEventListener('change', update)
    })

    return {isCoarse}
}