<script setup lang="ts">
import {computed, ref} from 'vue'
import BaseCalendar from "./BaseCalendar.vue"
import {useCalendarRange, type CalendarRangeChangePayload} from "@composables/calendar/useCalendarRange"
import {toYearKey, parseYearKey} from "@composables/calendar/calendarKeys"

const props = withDefaults(
    defineProps<{
      range?: boolean
      bookedFrom?: string | null
      bookedTo?: string | null
      placeholder?: string
      disabled?: boolean
      /** Close the popover after a definitive selection (default: true). */
      closeOnSelect?: boolean
      width?: string
    }>(),
    {
      range: false,
      bookedFrom: null,
      bookedTo: null,
      placeholder: 'Select a year',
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
// Year of reference for the displayed decade.
const displayedYear = ref(new Date().getFullYear())

const {pick, clear, isBoundary, isInRange} = useCalendarRange(props, emit)

const todayKey = computed(() => toYearKey(new Date()))

// Page of 12 years: one year of the previous decade + the 10 of the decade + 1 of the next one, to keep a homogeneous
// 3x4 grid (like Ant Design / Material selectors).
const decadeStart = computed(() => Math.floor((displayedYear.value - 1) / 10) * 10 - 1)

const years = computed(() =>
    Array.from({length: 12}, (_, i) => {
      const year = decadeStart.value + i
      return {
        year,
        key: String(year),
        inDecade: year >= decadeStart.value + 2 && year <= decadeStart.value + 11,
      }
    })
)

const headerLabel = computed(() => `${decadeStart.value + 2} – ${decadeStart.value + 11}`)

const triggerLabel = computed(() => {
  if (!props.bookedFrom) return ''
  if (!props.range) return props.bookedFrom

  if (!props.bookedTo) return `${props.bookedFrom} → …`
  return `${props.bookedFrom} → ${props.bookedTo}`
})

const selectYear = (key: string) => {
  const isFinal = pick(key)
  if (isFinal && props.closeOnSelect) {
    baseRef.value?.close()
  }
}

const handleNavigate = (direction: -1 | 1) => {
  displayedYear.value += direction * 10
}

const handleToday = () => selectYear(toYearKey(new Date()))

const syncDisplayedYear = () => {
  displayedYear.value = parseYearKey(props.bookedFrom)?.getFullYear() ?? new Date().getFullYear()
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
          v-for="item in years"
          :key="item.key"
          type="button"
          @click="selectYear(item.key)"
          class="flex items-center justify-center h-10 rounded-lg text-xs transition-all duration-100"
          :class="[
            item.inDecade ? 'text-zinc-700 dark:text-zinc-300' : 'text-zinc-300 dark:text-zinc-700',
            isBoundary(item.key)
              ? 'bg-orange-500 text-white font-semibold hover:bg-orange-500'
              : isInRange(item.key)
                ? 'bg-orange-100 dark:bg-orange-500/15'
                : 'hover:bg-orange-100 dark:hover:bg-orange-500/15',
            item.key === todayKey && !isBoundary(item.key) ? 'font-semibold text-orange-600 dark:text-orange-400' : '',
          ]"
      >
        {{ item.year }}
      </button>
    </div>
  </BaseCalendar>
</template>