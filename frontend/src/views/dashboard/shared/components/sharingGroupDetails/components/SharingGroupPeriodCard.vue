<script setup lang="ts">
import type {SharingPeriodOut, SharingPeriodStatus} from "@api/sharing.ts";
import {computed} from "vue";
import {Plus, Trash} from "@lucide/vue"

type PeriodCardProps = {
  new_period?: false
  period: SharingPeriodOut
  selectedPeriodId: string | null
  formatPeriod: (period: SharingPeriodOut) => string
  formatDateRange: (period: SharingPeriodOut) => string
  statusClass: (status: SharingPeriodStatus) => string
  statusLabel: (status: SharingPeriodStatus) => string
} | {
  new_period: true
  period?: never
  selectedPeriodId?: never
  formatPeriod?: never
  formatDateRange?: never
  statusClass?: never
  statusLabel?: never
}

const periodProps = computed(() => {
  if (props.new_period) return null
  return {
    period: props.period,
    selectedPeriodId: props.selectedPeriodId,
    formatPeriod: props.formatPeriod,
    formatDateRange: props.formatDateRange,
    statusClass: props.statusClass,
    statusLabel: props.statusLabel,
  }
})

const props = defineProps<PeriodCardProps>()

const emit = defineEmits<{
  select: [period: SharingPeriodOut]
  new: []
  delete: [period: SharingPeriodOut]
}>()

function onClick() {
  if (props.new_period) emit("new")
  else emit("select", props.period)
}

function onDelete() {
  if (!props.new_period) emit("delete", props.period)
}

const isPeriodStarted = () => {
  return props.period?.starts_on! <= new Date().toISOString()
}
</script>

<template>
  <button :data-period-id="periodProps?.period?.public_id"
          type="button"
          @click="onClick"
          class="relative min-w-40 shrink-0 snap-start rounded-xl border p-4 text-left transition group"
          :class="new_period
          ? 'border border-dashed border-zinc-300 dark:border-white/15 \n'+
              'hover:border-indigo-400 dark:hover:border-indigo-500 bg-white/40 dark:bg-white/2 \n'+
              'hover:bg-indigo-50/50 dark:hover:bg-indigo-500/5 transition-colors duration-200 flex \n'+
              'flex-col items-center justify-center gap-3 p-6 text-zinc-500 dark:text-zinc-400 \n'+
              'hover:text-indigo-600 dark:hover:text-indigo-400'
          : periodProps?.selectedPeriodId === periodProps?.period?.public_id
              ? 'border-indigo-500/60 bg-indigo-500/10 ring-1 ring-indigo-500/30'
              : 'border-zinc-200 bg-white hover:border-zinc-300 dark:border-white/10 dark:bg-zinc-900/70 dark:hover:border-white/20'"
  >
    <template v-if="periodProps">
      <span class="block text-sm font-semibold capitalize text-zinc-900 dark:text-white">
        {{ periodProps.formatPeriod(periodProps.period) }}
      </span>
      <span class="mt-1 block text-xs text-zinc-500 dark:text-zinc-400">
        {{ periodProps.formatDateRange(periodProps.period) }}
      </span>
      <span class="mt-3 inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium"
            :class="periodProps.statusClass(periodProps.period?.status)">
      {{ periodProps.statusLabel(periodProps.period?.status) }}
      </span>
    </template>
    <template v-else>
      <span class="text-sm font-semibold capitalize text-zinc-900 dark:text-white flex justify-center">
        <Plus/>
      </span>
    </template>
    <button v-if="periodProps && !isPeriodStarted()"
            @click.stop="onDelete"
            class="absolute -top-2 -right-2 group-hover:opacity-100 opacity-0 border rounded-full p-2
                   border-zinc-200 bg-white hover:border-zinc-300
                   dark:border-white/10 dark:bg-zinc-900/70 dark:hover:border-orange-600/70 dark:hover:bg-orange-600/10
                   transition group/delete">
      <Trash :size="16" class="group-hover/delete:text-orange-600 transition"/>
    </button>
  </button>
</template>
