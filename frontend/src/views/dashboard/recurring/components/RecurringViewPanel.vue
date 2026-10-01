<script setup lang="ts">
import {computed} from 'vue'
import type {RecurringRevision} from '@api/recurring.ts'
import type {RecurringTransactionView} from '@stores/recurring.ts'
import LucideDynamicIcon from '@components/icons/LucideDynamicIcon.vue'
import {ArrowLeftRight, Trash} from '@lucide/vue'
import RevisionRow from './RevisionRow.vue'
import RevisionForm from './RevisionForm.vue'
import ConfirmInlineDelete from './ConfirmInlineDelete.vue'
import {getLocale} from '@utils/locale.ts'

const props = defineProps<{
  recurring: RecurringTransactionView
  revisions: RecurringRevision[]
  activeRevisionId: string | null       // édition en cours
  isCreatingRevision: boolean
  pendingDeleteId: string | null
  isSaving: boolean
}>()

const emit = defineEmits<{
  startEditRule: []
  startCreateRevision: []
  startEditRevision: [revision: RecurringRevision]
  cancelRevisionForm: []
  saveCreateRevision: [payload: any]
  saveCorrectRevision: [revisionId: string, payload: any]
  askDeleteRevision: [revision: RecurringRevision]
  cancelDeleteRevision: []
  confirmDeleteRevision: [revisionId: string]
  askDeleteRecurring: []
}>()

const formatInterval = (count: number, unit: string): string => {
  const units: Record<string, string> = {day: 'day', week: 'week', month: 'month', year: 'year'}
  return count === 1 ? `Every ${units[unit]}` : `Every ${count} ${units[unit]}s`
}

const formatDate = (date: string) =>
    new Date(date).toLocaleDateString('fr-FR', {day: 'numeric', month: 'long', year: 'numeric'})

const viewAmount = computed(() => {
  const item = props.recurring
  return item.kind === 'transfer'
      ? Math.abs(Number(item.accounts.find((a) => Number(a.amount) < 0)?.amount ?? item.accounts[0]?.amount ?? 0))
      : Math.abs(Number(item.category?.amount ?? item.accounts[0]?.amount ?? 0))
})

const isCurrentRevision = (index: number) => {
  const revision = props.revisions[index]
  const next = props.revisions[index + 1]
  const today = new Date().toISOString().slice(0, 10)
  if (today < revision.effective_from) return false
  if (!next) return true
  return today < next.effective_from
}

const canDeleteRevision = computed(() => props.revisions.length > 1)
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex items-center gap-3">
      <div
          class="flex items-center justify-center w-11 h-11 rounded-xl shrink-0"
          :class="recurring.kind === 'income'
          ? 'bg-emerald-500/10 text-emerald-500'
          : recurring.kind === 'expense'
            ? 'bg-orange-500/10 text-orange-700'
            : 'bg-sky-500/10 text-sky-500'"
      >
        <LucideDynamicIcon v-if="recurring.kind !== 'transfer' && recurring.category?.icon?.src"
            :name="recurring.category?.icon?.src"
            :size="20"
        />
        <ArrowLeftRight v-else :size="20"/>
      </div>
      <div class="flex flex-col min-w-0">
        <span class="text-base font-medium text-zinc-900 dark:text-white truncate">{{ recurring.label }}</span>
        <span class="text-xs text-zinc-500 dark:text-zinc-400">
          {{ recurring.kind !== 'transfer' ? recurring.category?.name : 'Transfer' }}
        </span>
      </div>
      <span
          class="ml-auto font-mono text-lg font-semibold tabular-nums shrink-0"
          :class="recurring.kind === 'income' ? 'text-emerald-500 dark:text-emerald-400' : 'text-zinc-900 dark:text-white'"
      >
        {{ recurring.kind === 'income' ? '+' : recurring.kind === 'expense' ? '-' : '' }}{{
          viewAmount.toLocaleString(getLocale(), {style: 'currency', currency: recurring.currency})
        }}
      </span>
    </div>

    <div class="flex items-center gap-2">
      <span v-if="recurring.is_active"
            class="rounded-full bg-violet-100 px-2 py-0.5 text-[11px] font-medium text-violet-700 dark:bg-violet-500/15 dark:text-violet-300">
        Active
      </span>
      <span v-else
            class="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-500 dark:bg-white/5 dark:text-zinc-400">
        Inactive
      </span>
      <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400">
        {{ formatInterval(recurring.interval_count, recurring.interval_unit) }}
      </span>
      <button type="button" @click="emit('startEditRule')"
              class="ml-auto text-xs font-medium px-3 py-1.5 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900 hover:opacity-90 transition">
        Edit rule
      </button>
    </div>

    <div class="flex flex-col gap-2 rounded-xl border border-zinc-100 dark:border-white/5 p-4 text-sm">
      <div class="flex items-center justify-between">
        <span class="text-zinc-400">Started on</span>
        <span class="text-zinc-700 dark:text-zinc-300">{{ formatDate(recurring.start_date) }}</span>
      </div>
      <div class="flex items-center justify-between">
        <span class="text-zinc-400">Next occurrence</span>
        <span class="text-zinc-700 dark:text-zinc-300">{{ formatDate(recurring.next_run_on) }}</span>
      </div>
      <div v-if="recurring.end_date" class="flex items-center justify-between">
        <span class="text-zinc-400">Ends on</span>
        <span class="text-zinc-700 dark:text-zinc-300">{{ formatDate(recurring.end_date) }}</span>
      </div>
      <div v-if="recurring.max_occurrences" class="flex items-center justify-between">
        <span class="text-zinc-400">Occurrences</span>
        <span class="text-zinc-700 dark:text-zinc-300">{{
            recurring.occurrences_generated
          }} / {{ recurring.max_occurrences }}</span>
      </div>
      <div v-if="recurring.last_generated_on" class="flex items-center justify-between">
        <span class="text-zinc-400">Last generated</span>
        <span class="text-zinc-700 dark:text-zinc-300">{{ formatDate(recurring.last_generated_on) }}</span>
      </div>
      <div v-if="recurring.description" class="flex items-start justify-between gap-4">
        <span class="text-zinc-400 shrink-0">Description</span>
        <span class="text-zinc-700 dark:text-zinc-300 text-right">{{ recurring.description }}</span>
      </div>
    </div>

    <div class="flex flex-col gap-2 rounded-xl border border-zinc-100 dark:border-white/5 p-4 text-sm">
      <div class="flex items-center justify-between">
        <span class="text-zinc-100 font-semibold text-base">Revisions</span>
        <button
            v-if="!isCreatingRevision && !activeRevisionId"
            type="button" @click="emit('startCreateRevision')"
            class="text-xs font-medium px-3 py-1 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900 hover:opacity-90 transition"
        >
          + New revision
        </button>
      </div>

      <RevisionForm
          v-if="isCreatingRevision"
          :revision="undefined"
          :currency="recurring.currency"
          :min-date="recurring.start_date"
          :is-saving="isSaving"
          @cancel="emit('cancelRevisionForm')"
          @save-create="(payload) => emit('saveCreateRevision', payload)"
      />

      <template v-for="(revision, index) in revisions" :key="revision.public_id">
        <RevisionForm
            v-if="activeRevisionId === revision.public_id"
            :revision="revision"
            :currency="recurring.currency"
            :min-date="recurring.start_date"
            :is-saving="isSaving"
            @cancel="emit('cancelRevisionForm')"
            @save-correct="(payload) => emit('saveCorrectRevision', revision.public_id, payload)"
        />
        <ConfirmInlineDelete
            v-else-if="pendingDeleteId === revision.public_id"
            :message="`Remove revision from ${formatDate(revision.effective_from)}? Already generated transactions are not affected.`"
            :is-deleting="isSaving"
            @cancel="emit('cancelDeleteRevision')"
            @confirm="emit('confirmDeleteRevision', revision.public_id)"
        />
        <RevisionRow
            v-else
            :revision="revision"
            :currency="recurring.currency"
            :is-current="isCurrentRevision(index)"
            :can-delete="canDeleteRevision"
            @edit="emit('startEditRevision', revision)"
            @delete="emit('askDeleteRevision', revision)"
        />
      </template>
    </div>

    <button
        type="button"
        @click="emit('askDeleteRecurring')"
        class="self-start flex items-center gap-1.5 text-sm px-4 py-2 rounded-full text-red-500
             hover:bg-red-50 dark:hover:bg-red-900/10 transition"
    >
      <Trash :size="14"/>
      Delete recurring
    </button>
  </div>
</template>