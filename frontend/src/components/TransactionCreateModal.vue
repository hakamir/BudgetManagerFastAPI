<script setup lang="ts">
import {ref, computed, nextTick} from 'vue'
import type {CategoryGroupsWithCategoriesByTransactionType} from '@api/category.ts'
import type {TransactionCreate} from '@api/transaction.ts'
import BaseModal from '@components/BaseModal.vue'
import CategoryPicker from '@components/CategoryPicker.vue'
import LucideDynamicIcon from "@components/LucideDynamicIcon.vue";

// Local UI state only — not category models, so allowed alongside the
// interfaces imported above.
type TransactionType = 'expense' | 'income'

interface TransactionEntry {
  id: string
  label: string
  amount: number | null
  booked_on: string
  description: string
}

interface CategoryBlock {
  id: string
  type: TransactionType
  category_public_id: string | null
  entries: TransactionEntry[]
}

const props = defineProps<{
  modelValue: boolean
  categories: CategoryGroupsWithCategoriesByTransactionType
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  submit: [transactions: TransactionCreate[]]
}>()

const todayLocal = (): string => {
  const d = new Date()
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

const groupsFor = (type: TransactionType) => {
  return type === 'expense' ? props.categories.expense : props.categories.income
}

// --- entries (a dated transaction line within a category block) ---------

const newEntry = (defaultDate: string): TransactionEntry => {
  return {id: crypto.randomUUID(), label: '', description: '', amount: null, booked_on: defaultDate}
}

const labelRefs: Record<string, HTMLInputElement | null> = {}

const setLabelRef = (id: string, el: Element | null) => {
  labelRefs[id] = el as HTMLInputElement | null
}

const addEntry = (block: CategoryBlock) => {
  // New entry defaults to the previous entry's date within the same block —
  // consecutive transactions are very often the same day.
  const lastEntry = block.entries[block.entries.length - 1]
  const entry = newEntry(lastEntry ? lastEntry.booked_on : todayLocal())
  block.entries.push(entry)
  nextTick(() => labelRefs[entry.id]?.focus())
}

const removeEntry = (block: CategoryBlock, entryId: string) => {
  if (block.entries.length === 1) return
  block.entries = block.entries.filter((e) => e.id !== entryId)
}

// Enter on the last entry of a block adds a new entry (same category) and
// focuses it; on an earlier entry it jumps to the next one.
const onEntryEnter = (block: CategoryBlock, entryIndex: number) => {
  if (entryIndex === block.entries.length - 1) {
    addEntry(block)
  } else {
    labelRefs[block.entries[entryIndex + 1].id]?.focus()
  }
}

// --- blocks (a category + its list of entries) --------------------------

const newBlock = (): CategoryBlock => {
  return {
    id: crypto.randomUUID(),
    type: 'expense',
    category_public_id: null,
    entries: [newEntry(todayLocal())],
  }
}

const blocks = ref<CategoryBlock[]>([newBlock()])

const addBlock = () => {
  blocks.value.push(newBlock())
}

const removeBlock = (blockId: string) => {
  if (blocks.value.length === 1) return
  blocks.value = blocks.value.filter((b) => b.id !== blockId)
}

const setBlockType = (block: CategoryBlock, type: TransactionType) => {
  if (block.type === type) return
  block.type = type
  block.category_public_id = null // expense/income categories are disjoint sets
}

// --- validation / totals ---------------------------------------------------

const totalCount = computed(() => blocks.value.reduce((sum, b) => sum + b.entries.length, 0))

const isValid = computed(() => {
  if (blocks.value.length === 0) return false
  return blocks.value.every((b) => {
    if (!b.category_public_id || b.entries.length === 0) return false
    return b.entries.every((e) => !!e.label.trim() && typeof e.amount === 'number' && e.amount > 0)
  })
})

// Net balance of the batch: income adds, expense subtracts. Display helper
// only — TransactionCreate.amount is always sent positive, direction is
// derived server-side from the category.
const netTotal = computed(() =>
    blocks.value.reduce(
        (sum, b) =>
            sum + b.entries.reduce((s, e) => s + (b.type === 'income' ? (e.amount ?? 0) : -(e.amount ?? 0)), 0),
        0,
    ),
)

const close = () => {
  emit('update:modelValue', false)
}

const resetForm = () => {
  blocks.value = [newBlock()]
}

const submit = () => {
  if (!isValid.value) return
  const payload: TransactionCreate[] = blocks.value.flatMap((block) =>
      block.entries.map((entry) => ({
        category_public_id: block.category_public_id as string,
        amount: entry.amount as number,
        label: entry.label.trim(),
        description: entry.description.trim(),
        booked_on: entry.booked_on,
      })),
  )
  emit('submit', payload)
  resetForm()
  close()
}
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      :title="totalCount > 1 ? `${totalCount} transactions` : 'Nouvelle transaction'"
      max-width="max-w-2xl"
  >
    <div class="flex flex-col gap-3" @keydown.ctrl.enter.prevent="submit" @keydown.meta.enter.prevent="submit">
      <TransitionGroup
          enter-active-class="transition duration-150 ease-out"
          enter-from-class="opacity-0 -translate-y-1"
          enter-to-class="opacity-100 translate-y-0"
          leave-active-class="transition duration-100 ease-in"
          leave-from-class="opacity-100"
          leave-to-class="opacity-0"
      >
        <div
            v-for="block in blocks"
            :key="block.id"
            class="flex flex-col gap-3 p-3 rounded-xl border border-zinc-100 dark:border-white/5
                 bg-zinc-50/50 dark:bg-white/2"
        >
          <!-- Block header: type + category -->
          <div class="flex items-center justify-between gap-2 flex-wrap">
            <div class="flex items-center gap-2 flex-wrap">
              <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
                <button
                    type="button"
                    @click="setBlockType(block, 'expense')"
                    class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                    :class="
                    block.type === 'expense'
                      ? 'bg-white dark:bg-zinc-800 text-orange-600 dark:text-orange-400 shadow-sm'
                      : 'text-zinc-500 dark:text-zinc-400'
                  "
                >
                  Dépense
                </button>
                <button
                    type="button"
                    @click="setBlockType(block, 'income')"
                    class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                    :class="
                    block.type === 'income'
                      ? 'bg-white dark:bg-zinc-800 text-emerald-600 dark:text-emerald-400 shadow-sm'
                      : 'text-zinc-500 dark:text-zinc-400'
                  "
                >
                  Revenu
                </button>
              </div>

              <CategoryPicker
                  v-model="block.category_public_id"
                  :groups="groupsFor(block.type)"
                  :accent="block.type"
                  placeholder="Choisir la catégorie"
              />
            </div>

            <button
                v-if="blocks.length > 1"
                type="button"
                @click="removeBlock(block.id)"
                title="Supprimer cette catégorie et ses transactions"
                class="shrink-0 rounded-lg p-1.5 text-zinc-300 hover:text-red-500 transition"
            >
              <LucideDynamicIcon name="trash-2" :size="14"/>
            </button>
          </div>

          <!-- Entries: date, label, amount -->
          <div class="flex flex-col gap-2">
            <TransitionGroup
                enter-active-class="transition duration-150 ease-out"
                enter-from-class="opacity-0 -translate-y-1"
                enter-to-class="opacity-100 translate-y-0"
                leave-active-class="transition duration-100 ease-in"
                leave-from-class="opacity-100"
                leave-to-class="opacity-0"
            >
              <div v-for="(entry, entryIndex) in block.entries" :key="entry.id" class="flex flex-col gap-2">
                <div class="flex items-center gap-2">
                  <input
                      type="date"
                      v-model="entry.booked_on"
                      class="w-38 shrink-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                         dark:bg-white/5 px-2 py-1.5 text-xs text-zinc-700 dark:text-zinc-300"
                  />

                  <input
                      :ref="(el) => setLabelRef(entry.id, el as Element | null)"
                      v-model="entry.label"
                      type="text"
                      placeholder="Libellé"
                      @keydown.enter.prevent="onEntryEnter(block, entryIndex)"
                      class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                         dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                         placeholder:text-zinc-400"
                  />

                  <input
                      v-model.number="entry.amount"
                      type="number"
                      step="0.01"
                      min="0"
                      placeholder="0,00"
                      @keydown.enter.prevent="onEntryEnter(block, entryIndex)"
                      class="w-24 rounded-lg border border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5
                         px-2.5 py-1.5 text-sm font-mono tabular-nums text-right text-zinc-900 dark:text-white
                         placeholder:text-zinc-400"
                  />

                  <button
                      v-if="block.entries.length > 1"
                      type="button"
                      @click="removeEntry(block, entry.id)"
                      class="shrink-0 rounded-lg p-1.5 text-zinc-300 hover:text-red-500 transition"
                  >
                    <LucideDynamicIcon name="trash-2" :size="14"/>
                  </button>
                </div>
                <input
                    v-model="entry.description"
                    type="text"
                    placeholder="Description"
                    @keydown.enter.prevent="onEntryEnter(block, entryIndex)"
                    class="flex-1 min-w-0 rounded-lg border border-zinc-200 dark:border-white/10 bg-white
                         dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white
                         placeholder:text-zinc-400"
                >
              </div>

            </TransitionGroup>
          </div>

          <button
              type="button"
              @click="addEntry(block)"
              class="flex items-center justify-center gap-1.5 self-start text-xs font-medium px-3 py-1.5 rounded-lg
                   border border-dashed border-zinc-200 dark:border-white/10 text-zinc-400 hover:text-zinc-600
                   hover:border-zinc-300 dark:hover:text-zinc-300 transition"
          >
            <LucideDynamicIcon name="plus" :size="13"/>
            Ajouter une transaction
            <span class="text-zinc-300 dark:text-zinc-600">·</span>
            <span class="text-zinc-300 dark:text-zinc-600">Entrée ↵</span>
          </button>
        </div>
      </TransitionGroup>

      <button
          type="button"
          @click="addBlock"
          class="flex items-center justify-center gap-1.5 text-xs font-medium py-2 rounded-xl border border-dashed
               border-zinc-300 dark:border-white/20 text-zinc-500 dark:text-zinc-400 hover:text-zinc-700
               hover:border-zinc-400 dark:hover:text-zinc-200 transition"
      >
        <LucideDynamicIcon name="folder-plus" :size="14"/>
        Ajouter une catégorie
      </button>
    </div>

    <template #footer>
      <div class="flex items-center justify-between gap-3">
        <div class="text-xs text-zinc-500 dark:text-zinc-400">
          <span v-if="totalCount > 1">{{ totalCount }} transactions · </span>
          Solde net
          <span
              class="font-mono font-medium"
              :class="netTotal >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-zinc-700 dark:text-zinc-200'"
          >
            {{ netTotal >= 0 ? '+' : '' }}{{ netTotal.toLocaleString('fr-FR', {style: 'currency', currency: 'EUR'}) }}
          </span>
        </div>
        <div class="flex items-center gap-2">
          <button
              type="button"
              @click="close"
              class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
          >
            Annuler
          </button>
          <button
              type="button"
              :disabled="!isValid"
              @click="submit"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                   disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
          >
            {{ totalCount > 1 ? `Créer ${totalCount} transactions` : 'Créer' }}
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>