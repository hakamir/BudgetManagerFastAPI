<script setup lang="ts">
/**
 * BaseCalendar
 * ------------
 * Know nothing to day/month/year neither range of date.
 * It only manages the "shell" visually and interactively, common to
 * the 3 specialized calendars:
 *   - trigger input and icon
 *   - teleportable popover (escapes `overflow-hidden` of modals)
 *   - positioning (recalculated on scroll/resize) + click outside
 *   - navigation header (previous / label / next)
 *   - footer (Today / Clear)
 *
 * The parent component provides the content of the grid (days, months, or years) via the default slot.
 */
import {ref} from 'vue'
import {useI18n} from "vue-i18n";

import {CalendarDays, ChevronLeft, ChevronRight} from '@lucide/vue'
import {useCalendarPosition} from "@composables/calendar/useCalendarPosition"

const { t } = useI18n()

const props = withDefaults(
    defineProps<{
      /** Placeholder of the input when no value is selected. */
      placeholder?: string
      /** Formatted value (already localized) displayed in the input. */
      triggerLabel?: string
      /** Label of the popover header (ex: "April 2026", "2026", "2020 – 2029"). */
      headerLabel: string
      /** Display the "Clear" button in the footer. */
      hasValue?: boolean
      disabled?: boolean
      /** Width CSS of the input (ex: '160px', '12rem', '100%'). */
      width?: string
    }>(),
    {
      placeholder: 'Select',
      triggerLabel: '',
      hasValue: false,
      disabled: false,
      width: '9.5rem'
    }
)

const emit = defineEmits<{
  navigate: [direction: -1 | 1]
  today: []
  clear: []
  open: []
}>()

const triggerRef = ref<HTMLElement | null>(null)
const popoverRef = ref<HTMLElement | null>(null)

const {isOpen, position, toggle, close} = useCalendarPosition(triggerRef, popoverRef)

const handleToggle = () => {
  toggle()
  if (isOpen.value) emit('open')
}

const handleKeydown = (event: KeyboardEvent) => {
  if (props.disabled) return

  switch (event.key) {
    case 'Enter':
    case ' ':
      event.preventDefault()
      handleToggle()
      break

    case 'Escape':
      if (isOpen.value) {
        event.preventDefault()
        close()
      }
      break
  }
}

// Allow to parent component (DayCalendar, etc.) to close the popover
// itself after a selection (ex: in fixed date mode, or complete range).
defineExpose({close})
</script>

<template>
  <div ref="triggerRef" class="relative w-fit">
    <div class="relative">
      <input
          :value="triggerLabel"
          :placeholder="placeholder"
          :disabled="disabled"
          readonly
          @click="!disabled && handleToggle()"
          @keydown="handleKeydown"
          :style="{width}"
          class="shrink-0 rounded-lg
                 border border-zinc-200 dark:border-white/10
                 bg-white dark:bg-white/5
                 px-2 py-1.5 pr-8
                 text-xs text-zinc-700 dark:text-zinc-300
                 placeholder:text-zinc-400 dark:placeholder:text-zinc-500
                 outline-none cursor-pointer
                 transition
                 hover:border-zinc-300 dark:hover:border-white/20
                 focus:border-orange-400 dark:focus:border-orange-500/50
                 focus:ring-2 focus:ring-orange-500/10
                 disabled:opacity-50 disabled:cursor-not-allowed"
      />
      <CalendarDays :size="14"
                    class="absolute right-2 top-1/2 -translate-y-1/2
                     text-zinc-400 pointer-events-none"
      />
    </div>
  </div>

  <Teleport to="body">
    <Transition
        enter-active-class="transition duration-150 ease-out"
        enter-from-class="opacity-0 scale-95 -translate-y-1"
        enter-to-class="opacity-100 scale-100 translate-y-0"
        leave-active-class="transition duration-100 ease-in"
        leave-from-class="opacity-100 scale-100 translate-y-0"
        leave-to-class="opacity-0 scale-95 -translate-y-1"
    >
      <div
          v-if="isOpen"
          ref="popoverRef"
          class="fixed z-9999 w-72
                 rounded-2xl
                 border border-zinc-200 dark:border-white/10
                 bg-white/95 dark:bg-zinc-900/95
                 backdrop-blur-xl
                 shadow-2xl
                 p-4"
          :style="position"
      >
        <div class="flex items-center justify-between mb-4">
          <button
              type="button"
              @click="emit('navigate', -1)"
              class="flex items-center justify-center w-7 h-7 rounded-lg
                     text-zinc-500 dark:text-zinc-400
                     hover:bg-zinc-100 dark:hover:bg-white/10
                     hover:text-zinc-900 dark:hover:text-white transition"
          >
            <ChevronLeft :size="16"/>
          </button>

          <span class="text-sm font-semibold capitalize text-zinc-900 dark:text-white">
            {{ headerLabel }}
          </span>

          <button
              type="button"
              @click="emit('navigate', 1)"
              class="flex items-center justify-center w-7 h-7 rounded-lg
                     text-zinc-500 dark:text-zinc-400
                     hover:bg-zinc-100 dark:hover:bg-white/10
                     hover:text-zinc-900 dark:hover:text-white transition"
          >
            <ChevronRight :size="16"/>
          </button>
        </div>

        <!-- Grid provided by DayCalendar / MonthCalendar / YearCalendar -->
        <slot/>

        <div class="flex items-center justify-between mt-4 pt-3 border-t border-zinc-100 dark:border-white/5">
          <button
              type="button"
              @click="emit('today')"
              class="text-xs font-medium text-orange-600 dark:text-orange-400
                     hover:text-orange-700 dark:hover:text-orange-300 transition"
          >
            <slot name="today-label">{{ t('common.date.today') }}</slot>
          </button>

          <button
              v-if="hasValue"
              type="button"
              @click="emit('clear')"
              class="text-xs font-medium text-zinc-400 dark:text-zinc-500
                     hover:text-zinc-700 dark:hover:text-zinc-300 transition"
          >
            <slot name="clear-label">{{ t('common.ui.clear') }}</slot>
          </button>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>