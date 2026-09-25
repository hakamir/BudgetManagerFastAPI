<script setup lang="ts">
import type {RecurringRevision} from '@api/recurring.ts'
import LucideDynamicIcon from '@components/icons/LucideDynamicIcon.vue'
import {getLocale} from '@utils/locale.ts'

const props = defineProps<{
  revision: RecurringRevision
  currency: string
  isCurrent: boolean
  canDelete: boolean
}>()

const emit = defineEmits<{
  edit: [revision: RecurringRevision]
  delete: [revision: RecurringRevision]
}>()

const formatDate = (date: string) =>
    new Date(date).toLocaleDateString('fr-FR', {day: 'numeric', month: 'long', year: 'numeric'})
</script>

<template>
  <div
      class="flex items-center justify-between gap-3 border border-zinc-200 dark:border-white/5 p-3 rounded-xl"
      :class="isCurrent
      ? 'bg-blue-300/70 dark:bg-zinc-800 dark:text-zinc-100'
      : 'bg-indigo-100/50 dark:bg-transparent text-zinc-600'"
  >
    <div class="flex items-center gap-2 min-w-0">
      <span class="shrink-0">{{ formatDate(revision.effective_from) }}</span>
      <span
          v-if="isCurrent"
          class="rounded-full bg-cyan-100 px-2 py-0.5 text-[11px] font-medium shrink-0
               text-cyan-700 dark:bg-cyan-500/15 dark:text-cyan-300"
      >
        Current
      </span>
    </div>

    <div class="flex items-center gap-3 shrink-0">
      <span class="font-mono tabular-nums">
        {{ Number(revision.amount).toLocaleString(getLocale(), {style: 'currency', currency}) }}
      </span>
      <button
          type="button"
          @click="emit('edit', revision)"
          class="p-1.5 rounded-lg hover:bg-zinc-300 dark:hover:bg-white/10 transition"
          title="Modify revision"
      >
        <LucideDynamicIcon name="pencil" :size="14"/>
      </button>
      <button
          v-if="canDelete"
          type="button"
          @click="emit('delete', revision)"
          class="p-1.5 rounded-lg hover:bg-red-500/10 text-red-400 transition"
          title="Delete revision"
      >
        <LucideDynamicIcon name="trash-2" :size="14"/>
      </button>
    </div>
  </div>
</template>