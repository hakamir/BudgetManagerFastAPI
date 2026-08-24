<script setup lang="ts">
import {computed, onMounted, ref} from 'vue'
import {useTransactionStore} from "@stores/transaction.ts"
import {useCategoryStore} from "@stores/category.ts"
import type {CategoryGroupWithCategories} from "@api/category.ts";
import LucideDynamicIcon from "@components/LucideDynamicIcon.vue";

type TransactionType = 'all' | 'expense' | 'income'

const transactionStore = useTransactionStore()
const categoryStore = useCategoryStore()

onMounted(() => {
  transactionStore.fetchUserTransactions()
  categoryStore.fetchCategoryTree()
})

const typeFilter = ref<TransactionType>('all')
const categoryFilter = ref<Set<string>>(new Set()) // public_id(s) of selected parent group(s)

const transactions = computed(() => transactionStore.transactions ?? [])
const categories = computed(() => categoryStore.getAllCategories() as {
  expense: CategoryGroupWithCategories[]
  income: CategoryGroupWithCategories[]
})

const activeFilterCount = computed(
    () => categoryFilter.value.size + (typeFilter.value !== 'all' && categoryFilter.value.size === 0 ? 1 : 0)
)

// public_id (sub-category) -> public_id (parent group)
const categoryToGroup = computed(() => {
  const map = new Map<string, string>()
  const index = (groups: CategoryGroupWithCategories[]) => {
    groups.forEach(group => {
      group.categories.forEach(cat => map.set(cat.public_id, group.public_id))
    })
  }
  index(categories.value.expense)
  index(categories.value.income)
  return map
})

const filtered = computed(() => {
  return transactions.value.filter((tx) => {
    if (categoryFilter.value.size > 0) {
      const parentGroupId = tx.category
          ? categoryToGroup.value.get(tx.category.public_id)
          : undefined
      return !(!parentGroupId || !categoryFilter.value.has(parentGroupId));
    }
    return !(typeFilter.value !== 'all' && tx.direction !== typeFilter.value);
  })
})

const toggleCategoryFilter = (groupId: string, isExpense: boolean, event: MouseEvent) => {
  const next = new Set(categoryFilter.value)

  if (event.shiftKey) {
    // Multi-select: add/remove without touching the rest
    next.has(groupId) ? next.delete(groupId) : next.add(groupId)
  } else {
    // Single-select: replace, or clear if re-clicking the only selected chip
    if (next.size === 1 && next.has(groupId)) {
      next.clear()
    } else {
      next.clear()
      next.add(groupId)
    }
  }

  categoryFilter.value = next
  typeFilter.value = next.size === 0 ? 'all' : (isExpense ? 'expense' : 'income')
}

const clearFilters = () => {
  typeFilter.value = 'all'
  categoryFilter.value = new Set()
}

const visibleExpense = computed(() =>
    typeFilter.value === 'income' && categoryFilter.value.size === 0 ? [] : categories.value.expense
)
const visibleIncome = computed(() =>
    typeFilter.value === 'expense' && categoryFilter.value.size === 0 ? [] : categories.value.income
)
</script>

<template>
  <div class="flex flex-col gap-4">

    <!-- Header -->
    <div class="flex items-start flex-wrap gap-4 pb-4">


      <div class="flex items-center gap-2">
        <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">
          Transactions
        </h1>
        <Transition
            enter-active-class="transition duration-150 ease-out"
            enter-from-class="opacity-0 scale-95"
            enter-to-class="opacity-100 scale-100"
            leave-active-class="transition duration-100 ease-in"
            leave-from-class="opacity-100 scale-100"
            leave-to-class="opacity-0 scale-95"
        >
          <button
              v-if="activeFilterCount > 0"
              type="button"
              @click="clearFilters"
              class="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full
                   bg-zinc-900  text-white
                   hover:opacity-80 transition"
          >
            {{ activeFilterCount }} active
            <LucideDynamicIcon name="x" :size="12"/>
          </button>
        </Transition>
      </div>
    </div>

    <!-- Category chips: single fluid row -->
    <div v-if="visibleExpense.length" class="filter-row group relative flex items-center gap-2 flex-wrap">
      <span class="block text-sm uppercase text-zinc-400/70 select-none">Expense</span>
      <span class="w-px h-4 bg-zinc-200 dark:bg-white/10 mx-1"/>
      <button
          v-for="group in visibleExpense"
          :key="group.public_id"
          type="button"
          @click="toggleCategoryFilter(group.public_id, true, $event)"
          class="flex items-center gap-1.5 pl-2 pr-3 py-1.5 rounded-full text-xs font-medium
               border transition-all duration-150"
          :class="
          categoryFilter.has(group.public_id)
            ? 'border-orange-500/40 bg-orange-500/10 text-orange-700 dark:text-orange-300 ring-1 ring-orange-500/20'
            : 'border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 text-zinc-600 dark:text-zinc-400 ' +
             'hover:bg-orange-100 hover:border-orange-300 dark:hover:bg-orange-800/20 dark:hover:border-orange-800/70'
        "
      >
        <LucideDynamicIcon
            :name="group.icon?.src"
            :size="14"
            :class-name="categoryFilter.has(group.public_id) ? 'text-orange-600' : 'text-zinc-400'"
        />
        {{ group.name }}
      </button>
    </div>

    <div v-if="visibleIncome.length" class="filter-row group relative flex items-center gap-2 flex-wrap">
      <span class="block text-sm uppercase text-zinc-400/70 select-none">Income</span>
      <span class="w-px h-4 bg-zinc-200 dark:bg-white/10 mx-1"/>
      <button
          v-for="group in visibleIncome"
          :key="group.public_id"
          type="button"
          @click="toggleCategoryFilter(group.public_id, false, $event)"
          class="flex items-center gap-1.5 pl-2 pr-3 py-1.5 rounded-full text-xs font-medium
               border transition-all duration-150"
          :class="
          categoryFilter.has(group.public_id)
            ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 ring-1 ring-emerald-500/20'
            : 'border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 text-zinc-600 dark:text-zinc-400 ' +
             'hover:bg-emerald-100 hover:border-emerald-300 dark:hover:bg-emerald-800/20 dark:hover:border-emerald-800/70'
        "
      >
        <LucideDynamicIcon
            :name="group.icon?.src"
            :size="14"
            :class-name="categoryFilter.has(group.public_id) ? 'text-emerald-600' : 'text-zinc-400'"
        />
        {{ group.name }}
      </button>
    </div>

    <!-- Desktop-only hint, fades in on hover -->
    <span class="alt-hint pointer-events-none absolute -top-8 left-0 text-sm bg-zinc-600/25 px-3 py-1 rounded-3xl
               text-zinc-400 dark:text-zinc-300/80 opacity-0 transition-opacity duration-200">
      ⇧ Shift+click to select multiple
    </span>

    <!-- Transactions -->
    <div
        class="rounded-2xl border border-zinc-200 dark:border-white/10
             bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl
             shadow-xl p-6 flex flex-col gap-1"
    >
      <div
          v-for="tx in filtered"
          :key="tx.public_id"
          class="flex items-center justify-between py-3
               border-b border-zinc-100 dark:border-white/5 last:border-0"
      >
        <div class="flex items-center gap-3">
          <LucideDynamicIcon
              :name="tx.category?.icon?.src"
              :size="24"
              :class-name="tx.direction === 'income' ? 'text-emerald-500' : 'text-orange-700'"
          />

          <div class="flex flex-col">
            <span class="text-sm text-zinc-900 dark:text-white">{{ tx.label }}</span>
            <span class="text-xs text-zinc-500 dark:text-zinc-500">
              {{ tx.category?.name }} · {{ `${new Date(tx.created_at).toUTCString()}` }} ·
            </span>
          </div>
        </div>

        <span
            class="font-mono text-sm tabular-nums"
            :class="tx.direction === 'income' ? 'text-emerald-500 dark:text-emerald-400' : 'text-zinc-900 dark:text-white'"
        >
          {{ tx.direction === 'income' ? '+' : '-' }}{{
            Math.abs(tx.amount).toLocaleString('en-US', {style: 'currency', currency: tx.currency})
          }}
        </span>
      </div>

      <p v-if="filtered.length === 0" class="text-sm text-zinc-500 dark:text-zinc-400 text-center py-8">
        No transactions matching this filter.
      </p>
    </div>

  </div>
</template>

<style scoped>
@media (hover: hover) and (pointer: fine) {
  .filter-row:hover .alt-hint {
    opacity: 1;
  }
}
</style>