<script setup lang="ts">
import {ref, computed, watch} from 'vue'
import type {CategoryGroupsWithCategoriesByTransactionType} from '@api/category.ts'
import type {Transaction, TransactionUpdate} from '@api/transaction.ts'
import BaseModal from '@components/BaseModal.vue'
import CategoryPicker from '@components/CategoryPicker.vue'
import LucideDynamicIcon from '@components/LucideDynamicIcon.vue'

type TransactionType = 'expense' | 'income'
type ViewMode = 'view' | 'edit' | 'confirm-delete'

const props = defineProps<{
  modelValue: boolean
  transaction: Transaction | null
  categories: CategoryGroupsWithCategoriesByTransactionType
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  update: [publicId: string, payload: TransactionUpdate]
  delete: [publicId: string]
}>()

const mode = ref<ViewMode>('view')

// Reset to view mode whenever a new transaction is opened
watch(
    () => props.transaction?.public_id,
    () => (mode.value = 'view'),
)

// --- edit form state -----------------------------------------------------

const toDateInputValue = (value: Date | string): string => {
  const date = value instanceof Date ? value : new Date(value)
  const y = date.getFullYear()
  const m = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

const form = ref({
  type: 'expense' as TransactionType,
  category_public_id: null as string | null,
  label: '',
  amount: null as number | null,
  booked_on: '',
  description: '',
})

watch(
    () => props.transaction,
    (tx) => {
      if (!tx) return
      form.value = {
        type: tx.direction,
        category_public_id: tx.category?.public_id ?? null,
        label: tx.label,
        amount: Number(tx.amount),
        booked_on: toDateInputValue(tx.booked_on),
        description: tx.description ?? '',
      }
    },
    {immediate: true},
)

const groupsFor = (type: TransactionType) => {
  return type === 'expense' ? props.categories.expense : props.categories.income
}

const setFormType = (type: TransactionType) => {
  if (form.value.type === type) return
  form.value.type = type
  form.value.category_public_id = null // expense/income categories are disjoint sets
}

const isValid = computed(
    () => !!form.value.category_public_id
        && !!form.value.label.trim()
        && typeof form.value.amount === 'number'
        && form.value.amount > 0,
)

const startEdit = () => {
  mode.value = 'edit'
}

const cancelEdit = () => {
  mode.value = 'view'
}

const saveEdit = () => {
  if (!isValid.value || !props.transaction) return
  emit('update', props.transaction.public_id, {
    category_public_id: form.value.category_public_id as string,
    label: form.value.label.trim(),
    description: form.value.description.trim(),
    amount: form.value.amount as number,
    booked_on: form.value.booked_on,
  })
  close()
}

const confirmDelete = () => {
  if (!props.transaction) return
  emit('delete', props.transaction.public_id)
  close()
}

const close = () => {
  emit('update:modelValue', false)
}

const title = computed(() => {
  if (mode.value === 'edit') return 'Modify transaction'
  if (mode.value === 'confirm-delete') return 'Delete transaction'
  return 'Transaction details'
})
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      :title="title"
      max-width="max-w-lg"
  >
    <template v-if="transaction">

      <!-- ============ VIEW MODE ============ -->
      <div v-if="mode === 'view'" class="flex flex-col gap-5">
        <div class="flex items-center gap-3">
          <div
              class="flex items-center justify-center w-11 h-11 rounded-xl shrink-0"
              :class="transaction.direction === 'income'
                ? 'bg-emerald-500/10 text-emerald-500'
                : 'bg-orange-500/10 text-orange-700'"
          >
            <LucideDynamicIcon :name="transaction.category?.icon?.src" :size="20"/>
          </div>
          <div class="flex flex-col min-w-0">
            <span class="text-base font-medium text-zinc-900 dark:text-white truncate">
              {{ transaction.label }}
            </span>
            <span class="text-xs text-zinc-500 dark:text-zinc-400">
              {{ transaction.category?.name }}
            </span>
          </div>
          <span
              class="ml-auto font-mono text-lg font-semibold tabular-nums shrink-0"
              :class="transaction.direction === 'income'
                ? 'text-emerald-500 dark:text-emerald-400'
                : 'text-zinc-900 dark:text-white'"
          >
            {{ transaction.direction === 'income' ? '+' : '-' }}{{
              Math.abs(transaction.amount).toLocaleString('en-US', {
                style: 'currency',
                currency: transaction.currency,
              })
            }}
          </span>
        </div>

        <div class="flex flex-col gap-2 rounded-xl border border-zinc-100 dark:border-white/5 p-4 text-sm">
          <div class="flex items-center justify-between">
            <span class="text-zinc-400">Date</span>
            <span class="text-zinc-700 dark:text-zinc-300">
              {{ new Date(transaction.booked_on).toLocaleDateString('fr-FR', {
                day: 'numeric', month: 'long', year: 'numeric',
              }) }}
            </span>
          </div>
          <div v-if="transaction.description" class="flex items-start justify-between gap-4">
            <span class="text-zinc-400 shrink-0">Description</span>
            <span class="text-zinc-700 dark:text-zinc-300 text-right">{{ transaction.description }}</span>
          </div>
        </div>
      </div>

      <!-- ============ EDIT MODE ============ -->
      <div v-else-if="mode === 'edit'" class="flex flex-col gap-3">
        <div class="flex items-center gap-2 flex-wrap">
          <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
            <button
                type="button"
                @click="setFormType('expense')"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="form.type === 'expense'
                  ? 'bg-white dark:bg-zinc-800 text-orange-600 dark:text-orange-400 shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400'"
            >
              Dépense
            </button>
            <button
                type="button"
                @click="setFormType('income')"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="form.type === 'income'
                  ? 'bg-white dark:bg-zinc-800 text-emerald-600 dark:text-emerald-400 shadow-sm'
                  : 'text-zinc-500 dark:text-zinc-400'"
            >
              Revenu
            </button>
          </div>

          <CategoryPicker
              v-model="form.category_public_id"
              :groups="groupsFor(form.type)"
              :accent="form.type"
              placeholder="Choose the category"
          />
        </div>

        <div class="flex items-center gap-2">
          <input
              type="date"
              v-model="form.booked_on"
              class="w-38 shrink-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                   dark:bg-white/5 px-2 py-1.5 text-xs text-zinc-700 dark:text-zinc-300"
          />
          <input
              v-model="form.label"
              type="text"
              placeholder="Label"
              class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                   dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                   placeholder:text-zinc-400"
          />
          <input
              v-model.number="form.amount"
              type="number"
              step="0.01"
              min="0"
              placeholder="0,00"
              class="w-24 rounded-lg border border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5
                   px-2.5 py-1.5 text-sm font-mono tabular-nums text-right text-zinc-900 dark:text-white
                   placeholder:text-zinc-400"
          />
        </div>

        <input
            v-model="form.description"
            type="text"
            placeholder="Description"
            class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                 dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                 placeholder:text-zinc-400"
        />
      </div>

      <!-- ============ DELETE CONFIRMATION ============ -->
      <div v-else class="flex flex-col gap-3">
        <div class="flex items-start gap-3 rounded-xl border border-red-200 dark:border-red-900/40
                    bg-red-50 dark:bg-red-900/10 p-4">
          <LucideDynamicIcon name="triangle-alert" :size="18" class-name="text-red-500 shrink-0 mt-0.5"/>
          <p class="text-sm text-red-700 dark:text-red-300">
            This action cannot be reversed. The transaction <strong>« {{ transaction.label }} »</strong> will be permanently deleted.
          </p>
        </div>
      </div>
    </template>

    <template #footer>
      <!-- VIEW footer: delete / edit -->
      <div v-if="mode === 'view'" class="flex items-center justify-between gap-3">
        <button
            type="button"
            @click="mode = 'confirm-delete'"
            class="flex items-center gap-1.5 text-sm px-4 py-2 rounded-full text-red-500
                 hover:bg-red-50 dark:hover:bg-red-900/10 transition"
        >
          <LucideDynamicIcon name="trash-2" :size="14"/>
          Delete
        </button>
        <button
            type="button"
            @click="startEdit"
            class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                 hover:opacity-90 transition"
        >
          Update
        </button>
      </div>

      <!-- EDIT footer: cancel / save -->
      <div v-else-if="mode === 'edit'" class="flex items-center justify-end gap-2">
        <button
            type="button"
            @click="cancelEdit"
            class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
        >
          Cancel
        </button>
        <button
            type="button"
            :disabled="!isValid"
            @click="saveEdit"
            class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                 disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
        >
          Save
        </button>
      </div>

      <!-- DELETE CONFIRM footer: cancel / confirm -->
      <div v-else class="flex items-center justify-end gap-2">
        <button
            type="button"
            @click="mode = 'view'"
            class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
        >
          Cancel
        </button>
        <button
            type="button"
            @click="confirmDelete"
            class="text-sm font-medium px-4 py-2 rounded-full bg-red-500 text-white hover:opacity-90 transition"
        >
          Confirm deletion
        </button>
      </div>
    </template>
  </BaseModal>
</template>