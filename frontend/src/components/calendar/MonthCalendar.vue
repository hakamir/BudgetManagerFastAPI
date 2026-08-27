<script setup lang="ts">
import {computed, ref} from 'vue'
import BaseCalendar from "./BaseCalendar.vue"
import {useCalendarRange, type CalendarRangeChangePayload} from "@composables/calendar/useCalendarRange"
import {getMonthLabels, formatDisplayMonth} from "@composables/calendar/calendarLocale"
import {toMonthKey, parseMonthKey} from "@composables/calendar/calendarKeys"
import {getLocale} from "@utils/locale.ts"

const props = withDefaults(
    defineProps<{
      range?: boolean
      bookedFrom?: string | null
      bookedTo?: string | null
      placeholder?: string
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
      placeholder: 'Select a month',
      disabled: false,
      closeOnSelect: true,
      width: '9.5rem'
    }
)

const emit = defineEmits<{
  'update:bookedFrom': [value: string | null]
  'update:bookedTo': [value: string | null]
  'change': [payload: CalendarRangeChangePayload]
}>()

const baseRef = ref<InstanceType<typeof BaseCalendar> | null>(null)
const displayedYear = ref(new Date().getFullYear())

const locale = computed(() => props.locale ?? getLocale())
const monthLabels = computed(() => getMonthLabels(locale.value, 'short'))
const headerLabel = computed(() => String(displayedYear.value))

const {pick, clear, isBoundary, isInRange} = useCalendarRange(props, emit)

const todayKey = computed(() => toMonthKey(new Date()))

const months = computed(() =>
    monthLabels.value.map((label, index) => {
      const date = new Date(displayedYear.value, index, 1)
      return {label, key: toMonthKey(date)}
    })
)

const triggerLabel = computed(() => {
  const from = parseMonthKey(props.bookedFrom)
  if (!from) return ''
  const fromLabel = formatDisplayMonth(from, locale.value)
  if (!props.range) return fromLabel

  const to = parseMonthKey(props.bookedTo)
  if (!to) return `${fromLabel} → …`
  return `${fromLabel} → ${formatDisplayMonth(to, locale.value)}`
})

const selectMonth = (key: string) => {
  const isFinal = pick(key)
  if (isFinal && props.closeOnSelect) {
    baseRef.value?.close()
  }
}

const handleNavigate = (direction: -1 | 1) => {
  displayedYear.value += direction
}

const handleToday = () => selectMonth(toMonthKey(new Date()))

const syncDisplayedYear = () => {
  displayedYear.value = parseMonthKey(props.bookedFrom)?.getFullYear() ?? new Date().getFullYear()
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
      @open="syncDisplayedYear"
  >
    <div class="grid grid-cols-3 gap-2">
      <button
          v-for="month in months"
          :key="month.key"
          type="button"
          @click="selectMonth(month.key)"
          class="flex items-center justify-center h-10 rounded-lg text-xs capitalize transition-all duration-100"
          :class="[
            isBoundary(month.key)
              ? 'bg-orange-500 text-white font-semibold hover:bg-orange-500'
              : isInRange(month.key)
                ? 'bg-orange-100 dark:bg-orange-500/15 text-zinc-700 dark:text-zinc-300'
                : 'text-zinc-700 dark:text-zinc-300 hover:bg-orange-100 dark:hover:bg-orange-500/15',
            month.key === todayKey && !isBoundary(month.key) ? 'font-semibold text-orange-600 dark:text-orange-400' : '',
          ]"
      >
        {{ month.label }}
      </button>
    </div>
  </BaseCalendar>
</template>