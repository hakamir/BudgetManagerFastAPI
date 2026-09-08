```vue
<script setup lang="ts">
/**
 * WeekCalendar
 * ------------
 * Calendar specialized for selecting complete weeks.
 *
 * Clicking any day selects the whole week containing that day.
 *
 * Example (fr-FR):
 *   2026-09-08 → 2026-09-14
 *
 * In range mode, two weeks can be selected:
 *   2026-09-01 → 2026-09-14
 *
 * The first day of the week depends on the locale.
 */
import {computed, ref} from 'vue'
import BaseCalendar from './BaseCalendar.vue'
import {
  getFirstWeekday,
  getWeekdayLabels,
  formatDisplayDate,
  formatDisplayMonth,
} from '@composables/calendar/calendarLocale'
import {toDayKey, parseDayKey} from '@composables/calendar/calendarKeys'
import {getLocale} from '@utils/locale.ts'

type WeekChangePayload = {
  bookedFrom: string | null
  bookedTo: string | null
}

const props = withDefaults(
    defineProps<{
      /** Activate range mode (multiple consecutive weeks). */
      range?: boolean
      /** First day of the selected week/range. */
      bookedFrom?: string | null
      /** Last day of the selected week/range. */
      bookedTo?: string | null
      placeholder?: string
      /** Locale used to determine the first weekday and labels. */
      locale?: string
      disabled?: boolean
      /** Close the popover after a definitive selection. */
      closeOnSelect?: boolean
      width?: string
    }>(),
    {
      range: false,
      bookedFrom: null,
      bookedTo: null,
      placeholder: 'Select a week',
      disabled: false,
      closeOnSelect: true,
      width: '9.5rem',
    }
)

const emit = defineEmits<{
  'update:bookedFrom': [value: string | null]
  'update:bookedTo': [value: string | null]
  change: [payload: WeekChangePayload]
}>()

const baseRef = ref<InstanceType<typeof BaseCalendar> | null>(null)
const displayedDate = ref(new Date())

const locale = computed(() => props.locale ?? getLocale())

const weekdayLabels = computed(() =>
    getWeekdayLabels(locale.value)
)

const headerLabel = computed(() =>
    formatDisplayMonth(displayedDate.value, locale.value)
)

const todayKey = computed(() => toDayKey(new Date()))

/**
 * Return a new Date without any time component.
 */
const startOfDay = (date: Date): Date =>
    new Date(
        date.getFullYear(),
        date.getMonth(),
        date.getDate(),
    )

/**
 * Return the first day of the week containing `date`.
 *
 * getFirstWeekday() returns the locale-specific first weekday:
 *   0 = Sunday
 *   1 = Monday
 *   ...
 */
const getWeekStart = (date: Date): Date => {
  const normalized = startOfDay(date)
  const firstWeekday = getFirstWeekday(locale.value)

  const offset =
      (normalized.getDay() - firstWeekday + 7) % 7

  normalized.setDate(normalized.getDate() - offset)

  return normalized
}

/**
 * Return the last day of the week containing `date`.
 */
const getWeekEnd = (date: Date): Date => {
  const start = getWeekStart(date)

  const end = new Date(start)
  end.setDate(end.getDate() + 6)

  return end
}

/**
 * Convert a week to a stable identifier.
 *
 * We use the first day of the week as the identity of the week.
 */
const weekKey = (date: Date): string =>
    toDayKey(getWeekStart(date))

/**
 * Return whether two dates belong to the same week.
 */
const isSameWeek = (a: Date, b: Date): boolean =>
    weekKey(a) === weekKey(b)

/**
 * Generate the 6 × 7 calendar grid.
 *
 * As with DayCalendar, the grid always contains 42 cells so that
 * the popover keeps a stable height while navigating months.
 */
const calendarDays = computed(() => {
  const year = displayedDate.value.getFullYear()
  const month = displayedDate.value.getMonth()

  const firstDay = new Date(year, month, 1)
  const lastDay = new Date(year, month + 1, 0)

  const firstWeekday = getFirstWeekday(locale.value)

  const leading =
      (firstDay.getDay() - firstWeekday + 7) % 7

  const days: Array<{
    date: Date
    key: string
    currentMonth: boolean
  }> = []

  // Previous month's days.
  for (let i = leading - 1; i >= 0; i--) {
    const d = new Date(year, month, -i)

    days.push({
      date: d,
      key: toDayKey(d),
      currentMonth: false,
    })
  }

  // Current month's days.
  for (let day = 1; day <= lastDay.getDate(); day++) {
    const d = new Date(year, month, day)

    days.push({
      date: d,
      key: toDayKey(d),
      currentMonth: true,
    })
  }

  // Following month's days.
  const remaining = 42 - days.length

  for (let day = 1; day <= remaining; day++) {
    const d = new Date(year, month + 1, day)

    days.push({
      date: d,
      key: toDayKey(d),
      currentMonth: false,
    })
  }

  return days
})

/**
 * Current selection represented as week boundaries.
 */
const selectedFrom = computed(() =>
    parseDayKey(props.bookedFrom)
)

const selectedTo = computed(() =>
    parseDayKey(props.bookedTo)
)

/**
 * Return true if the given day belongs to the selected range.
 */
const isInSelectedRange = (date: Date): boolean => {
  const from = selectedFrom.value
  if (!from) return false

  const to = selectedTo.value ?? from

  const day = startOfDay(date)

  return day >= startOfDay(from) && day <= startOfDay(to)
}

/**
 * Return true if the given day belongs to either boundary week.
 *
 * This is used to give the start/end weeks a stronger visual state.
 */
const isBoundaryWeek = (date: Date): boolean => {
  const from = selectedFrom.value
  if (!from) return false

  const to = selectedTo.value ?? from

  return (
      isSameWeek(date, from) ||
      isSameWeek(date, to)
  )
}

/**
 * Return true if the given day belongs to the currently hovered week.
 */
const hoveredWeekStart = ref<string | null>(null)

const isHoveredWeek = (date: Date): boolean => {
  if (!hoveredWeekStart.value) return false

  return weekKey(date) === hoveredWeekStart.value
}

const handleMouseEnter = (date: Date) => {
  hoveredWeekStart.value = weekKey(date)
}

const handleMouseLeave = () => {
  hoveredWeekStart.value = null
}

/**
 * Format the selected range displayed inside the trigger input.
 */
const triggerLabel = computed(() => {
  const from = selectedFrom.value

  if (!from) return ''

  const fromLabel = formatDisplayDate(
      from,
      locale.value,
  )

  if (!props.range) {
    const to = getWeekEnd(from)

    return `${fromLabel} → ${formatDisplayDate(to, locale.value)}`
  }

  const to = selectedTo.value

  if (!to) {
    const weekEnd = getWeekEnd(from)

    return `${fromLabel} → ${formatDisplayDate(weekEnd, locale.value)}`
  }

  return `${fromLabel} → ${formatDisplayDate(to, locale.value)}`
})

/**
 * Emit the current selection.
 */
const emitChange = (
    from: Date | null,
    to: Date | null,
) => {
  const fromKey = from ? toDayKey(from) : null
  const toKey = to ? toDayKey(to) : null

  emit('update:bookedFrom', fromKey)
  emit('update:bookedTo', toKey)

  emit('change', {
    bookedFrom: fromKey,
    bookedTo: toKey,
  })
}

/**
 * Select the complete week containing `date`.
 */
const selectWeek = (date: Date) => {
  const weekStart = getWeekStart(date)
  const weekEnd = getWeekEnd(date)

  /*
   * Non-range mode:
   *
   * Clicking any day immediately selects the complete week.
   */
  if (!props.range) {
    emitChange(weekStart, weekEnd)

    if (props.closeOnSelect) {
      baseRef.value?.close()
    }

    return
  }

  /*
   * Range mode.
   *
   * No selection yet:
   *   start = selected week
   *
   * First week selected:
   *   clicking an earlier week creates a range from clicked → existing
   *   clicking a later week creates a range from existing → clicked
   *
   * Existing range:
   *   start a new range from the clicked week.
   */
  const from = selectedFrom.value
  const to = selectedTo.value

  if (!from || (from && to && !isSameWeek(from, to))) {
    emitChange(weekStart, null)
    return
  }

  if (from && isSameWeek(from, weekStart)) {
    emitChange(weekStart, weekEnd)

    if (props.closeOnSelect) {
      baseRef.value?.close()
    }

    return
  }

  if (from < weekStart) {
    emitChange(from, weekEnd)
  } else {
    emitChange(weekStart, getWeekEnd(from))
  }

  if (props.closeOnSelect) {
    baseRef.value?.close()
  }
}

/**
 * Navigate one month backward/forward.
 */
const handleNavigate = (direction: -1 | 1) => {
  displayedDate.value = new Date(
      displayedDate.value.getFullYear(),
      displayedDate.value.getMonth() + direction,
      1,
  )
}

/**
 * Select the current week.
 */
const handleToday = () => {
  selectWeek(new Date())
}

/**
 * Clear the current selection.
 */
const clear = () => {
  emitChange(null, null)
}

/**
 * When opening the calendar, position the displayed month on the
 * currently selected week.
 */
const syncDisplayedDate = () => {
  displayedDate.value =
      selectedFrom.value ??
      new Date()
}
</script>

<template>
  <BaseCalendar
      ref="baseRef"
      :placeholder="placeholder"
      :trigger-label="triggerLabel"
      :header-label="headerLabel"
      :has-value="!!bookedFrom"
      :disabled="disabled"
      :width="width"
      @navigate="handleNavigate"
      @today="handleToday"
      @clear="clear"
      @open="syncDisplayedDate"
  >
    <!-- Weekday header -->
    <div class="grid grid-cols-7 mb-1">
      <span
          v-for="(day, i) in weekdayLabels"
          :key="i"
          class="h-8 flex items-center justify-center
                 text-[10px] font-semibold uppercase
                 text-zinc-400 dark:text-zinc-500"
      >
        {{ day }}
      </span>
    </div>

    <!-- Calendar days -->
    <div class="grid grid-cols-7 gap-y-1">
      <button
          v-for="item in calendarDays"
          :key="item.key"
          type="button"
          @click="selectWeek(item.date)"
          @mouseenter="handleMouseEnter(item.date)"
          @mouseleave="handleMouseLeave"
          class="relative flex items-center justify-center
                 w-8 h-8 mx-auto rounded-lg
                 text-xs transition-all duration-100"
          :class="[
            item.currentMonth
              ? 'text-zinc-700 dark:text-zinc-300'
              : 'text-zinc-300 dark:text-zinc-700',

            isBoundaryWeek(item.date)
              ? 'bg-orange-500 text-white font-semibold hover:bg-orange-500'
              : isInSelectedRange(item.date)
                ? 'bg-orange-100 dark:bg-orange-500/15'
                : isHoveredWeek(item.date)
                  ? 'bg-orange-100 dark:bg-orange-500/15'
                  : 'hover:bg-orange-100 dark:hover:bg-orange-500/15',

            item.key === todayKey && !isBoundaryWeek(item.date)
              ? 'font-semibold text-orange-600 dark:text-orange-400'
              : '',
          ]"
      >
        {{ item.date.getDate() }}

        <!-- Today indicator -->
        <span
            v-if="
              item.key === todayKey &&
              !isBoundaryWeek(item.date)
            "
            class="absolute bottom-0.5 w-1 h-1 rounded-full
                   bg-orange-500"
        />
      </button>
    </div>
  </BaseCalendar>
</template>
```
