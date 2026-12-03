<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from "vue-i18n";
import BaseCalendar from "./BaseCalendar.vue"
import {useCalendarRange, type CalendarRangeChangePayload} from "@composables/calendar/useCalendarRange"
import {getFirstWeekday, getWeekdayLabels, formatDisplayDate, formatDisplayMonth} from "@composables/calendar/calendarLocale"
import {toDayKey, parseDayKey} from "@composables/calendar/calendarKeys"
import {getLocale} from "@utils/locale.ts"

const { t } = useI18n()

const props = withDefaults(
    defineProps<{
      /** Activate the range mode (bookedFrom !== bookedTo possible). */
      range?: boolean
      /** Start date if range mode is active. If not, reference your v-model to bookedTo and bookedFrom. */
      bookedFrom?: string | null
      /** End date if range mode is active. If not, reference your v-model to bookedTo and bookedFrom. */
      bookedTo?: string | null
      placeholder?: string
      /** Locale to use, otherwise getLocale() */
      locale?: string
      disabled?: boolean
      /** Close the popover after a definitive selection (default: true). */
      closeOnSelect?: boolean
      width?: string
    }>(),
    {
      range: false,
      bookedFrom: null,
      bookedTo: null,
      disabled: false,
      closeOnSelect: true,
      width: '9.5rem'
    }
)

const placeholder = computed(
  () => props.placeholder ?? t('dashboard.calendar.placeholder')
)

const emit = defineEmits<{
  'update:bookedFrom': [value: string | null]
  'update:bookedTo': [value: string | null]
  /** Definitive selection: single date chosen, or 2nd bound of the range set. */
  'change': [payload: CalendarRangeChangePayload]
}>()

const baseRef = ref<InstanceType<typeof BaseCalendar> | null>(null)
const displayedDate = ref(new Date())

const locale = computed(() => props.locale ?? getLocale())
const weekdayLabels = computed(() => getWeekdayLabels(locale.value))
const headerLabel = computed(() => formatDisplayMonth(displayedDate.value, locale.value))

const {pick, clear, isBoundary, isInRange} = useCalendarRange(props, emit)

const todayKey = computed(() => toDayKey(new Date()))

const calendarDays = computed(() => {
  const year = displayedDate.value.getFullYear()
  const month = displayedDate.value.getMonth()

  const firstDay = new Date(year, month, 1)
  const lastDay = new Date(year, month + 1, 0)
  const firstWeekday = getFirstWeekday(locale.value)
  const leading = (firstDay.getDay() - firstWeekday + 7) % 7

  const days: Array<{date: Date; key: string; currentMonth: boolean}> = []

  for (let i = leading - 1; i >= 0; i--) {
    const d = new Date(year, month, -i)
    days.push({date: d, key: toDayKey(d), currentMonth: false})
  }

  for (let day = 1; day <= lastDay.getDate(); day++) {
    const d = new Date(year, month, day)
    days.push({date: d, key: toDayKey(d), currentMonth: true})
  }

  // Stable grid of 6 weeks.
  const remaining = 42 - days.length
  for (let day = 1; day <= remaining; day++) {
    const d = new Date(year, month + 1, day)
    days.push({date: d, key: toDayKey(d), currentMonth: false})
  }

  return days
})

const triggerLabel = computed(() => {
  const from = parseDayKey(props.bookedFrom)
  if (!from) return ''
  const fromLabel = formatDisplayDate(from, locale.value)
  if (!props.range) return fromLabel

  const to = parseDayKey(props.bookedTo)
  if (!to) return `${fromLabel} → …`
  return `${fromLabel} → ${formatDisplayDate(to, locale.value)}`
})

const selectDate = (date: Date) => {
  const key = toDayKey(date)
  const isFinal = pick(key)

  // pick() return true in fix mode, or when the 2nd bound has just been set
  if (isFinal && props.closeOnSelect) {
    baseRef.value?.close()
  }
}

const handleNavigate = (direction: -1 | 1) => {
  displayedDate.value = new Date(displayedDate.value.getFullYear(), displayedDate.value.getMonth() + direction, 1)
}

const handleToday = () => selectDate(new Date())

const syncDisplayedDate = () => {
  displayedDate.value = parseDayKey(props.bookedFrom) ?? new Date()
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
    <div class="grid grid-cols-7 mb-1">
      <span
          v-for="(day, i) in weekdayLabels"
          :key="i"
          class="h-8 flex items-center justify-center text-[10px] font-semibold uppercase text-zinc-400 dark:text-zinc-500"
      >
        {{ day }}
      </span>
    </div>

    <div class="grid grid-cols-7 gap-y-1">
      <button
          v-for="item in calendarDays"
          :key="item.key"
          type="button"
          @click="selectDate(item.date)"
          class="relative flex items-center justify-center w-8 h-8 mx-auto rounded-lg text-xs transition-all duration-100"
          :class="[
            item.currentMonth ? 'text-zinc-700 dark:text-zinc-300' : 'text-zinc-300 dark:text-zinc-700',
            isBoundary(item.key)
              ? 'bg-orange-500 text-white font-semibold hover:bg-orange-500'
              : isInRange(item.key)
                ? 'bg-orange-100 dark:bg-orange-500/15'
                : 'hover:bg-orange-100 dark:hover:bg-orange-500/15',
            item.key === todayKey && !isBoundary(item.key) ? 'font-semibold text-orange-600 dark:text-orange-400' : '',
          ]"
      >
        {{ item.date.getDate() }}
        <span
            v-if="item.key === todayKey && !isBoundary(item.key)"
            class="absolute bottom-0.5 w-1 h-1 rounded-full bg-orange-500"
        />
      </button>
    </div>
  </BaseCalendar>
</template>