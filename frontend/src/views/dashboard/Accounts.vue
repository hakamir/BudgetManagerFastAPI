<script setup lang="ts">
import {computed, nextTick, onMounted, onUnmounted, ref, watch} from 'vue'
import {useTransactionStore} from "@stores/transaction.ts"
import {useCategoryStore} from "@stores/category.ts"
import type {CategoryGroupsWithCategoriesByTransactionType} from "@api/category.ts";
import LucideDynamicIcon from "@components/LucideDynamicIcon.vue";
import type {Transaction, TransactionUpdate} from "@api/transaction.ts";
import TransactionDetailModal from "@views/dashboard/components/transactions/TransactionDetailModal.vue";
import DayCalendar from "@components/calendar/DayCalendar.vue";
import {useAccountStore} from "@stores/account.ts";

const transactionStore = useTransactionStore()
const categoryStore = useCategoryStore()
const accountStore = useAccountStore()

const loadMoreTrigger = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null

const scrollContainer = ref<HTMLElement | null>(null)

onMounted(async () => {
  await accountStore.fetchUserAccounts()
  await transactionStore.setAccountFilter(accountStore.accounts[0].public_id)
  await categoryStore.fetchCategoryTree()

  observer = new IntersectionObserver((entries) => {
        if (entries[0].isIntersecting) {
          transactionStore.fetchUserTransactions()
        }
      },
      {
        root: scrollContainer.value,
        rootMargin: '200px',
        threshold: 0.1,
      }
  )

  if (loadMoreTrigger.value) {
    observer.observe(loadMoreTrigger.value)
  }
  await nextTick(updateHighlight)
  resizeObserver = new ResizeObserver(() => updateHighlight())
  if (tabsContainer.value) resizeObserver.observe(tabsContainer.value)
})

onUnmounted(() => {
  observer?.disconnect()
  resizeObserver?.disconnect()
})

const categoryFilter = ref<Set<string>>(new Set()) // public_id(s) of selected parent group(s)

const transactions = computed(() => transactionStore.transactions ?? [])
const categories = computed(() => categoryStore.getAllCategories() as CategoryGroupsWithCategoriesByTransactionType)

const activeFilterCount = computed(() => categoryFilter.value.size)

// Logic behind the category filter toggle. Holding shift on click toggles multiple categories.
// Single click replaces the current selection.
// If only one category is selected, clicking it again clears the filter.
const toggleCategoryFilter = async (groupId: string, event: MouseEvent) => {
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
  await transactionStore.setCategoryGroupFilter([...next])
}

const clearFilters = async () => {
  categoryFilter.value = new Set()
  await transactionStore.setCategoryGroupFilter([])
}

const visibleExpense = computed(() => categories.value.expense)

const visibleIncome = computed(() => categories.value.income)


// --- TRANSACTION UPDATE LOGIC (Modal) ------------------------------------------------- //

const selected = ref<Transaction | null>(null)
const detailModalOpen = ref(false)

const selectTransaction = (transaction: Transaction) => {
  selected.value = transaction
  detailModalOpen.value = true
}

const handleUpdate = (publicId: string, payload: TransactionUpdate) => {
  transactionStore.updateUserTransaction(publicId, payload)
}

const handleDelete = (publicId: string) => {
  transactionStore.deleteUserTransaction(publicId)
}


const onDateRangeChange = () => {
  transactionStore.fetchUserTransactions(true)
}

// --- Account ------------------------------------------------------------------------- //
const accounts = computed(() => accountStore.accounts ?? [])

const selectedAccountId = ref<string | undefined>(undefined)

const selectedAccount = computed(() =>
    accounts.value.find(account => account.public_id === selectedAccountId.value)
)

watch(
    accounts,
    (list) => {
      if (!selectedAccountId.value && list.length > 0) {
        selectedAccountId.value = list[0].public_id
      }
    },
    {immediate: true},
)

const tabsContainer = ref<HTMLElement | null>(null)
const tabRefs = ref<Record<string, HTMLElement | null>>({})

const setTabRef = (id: string, el: Element | null) => {
  tabRefs.value[id] = el as HTMLElement | null
}

const highlightStyle = ref({transform: 'translateX(0px)', width: '0px', opacity: 0})

const updateHighlight = () => {
  const el = selectedAccountId.value ? tabRefs.value[selectedAccountId.value] : null
  if (!el) {
    highlightStyle.value = {...highlightStyle.value, opacity: 0}
    return
  }
  highlightStyle.value = {
    transform: `translateX(${el.offsetLeft}px)`,
    width: `${el.offsetWidth}px`,
    opacity: 1,
  }
}

watch(selectedAccountId, () => nextTick(updateHighlight))
watch(accounts, () => nextTick(updateHighlight))

// Recalculate if the container changes size (resize window, font that
// finishes loading, adding/removing accounts that change widths).
let resizeObserver: ResizeObserver | null = null

const selectAccount = async (publicId: string) => {
  selectedAccountId.value = publicId
  await transactionStore.setAccountFilter(publicId)
}

</script>

<template>
  <div class="flex flex-col h-full min-h-0 gap-4">

    <!-- Header -->
    <div class="flex items-start flex-wrap gap-4 pb-8">


      <div class="flex items-center gap-2">
        <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">
          Accounts
        </h1>

        <!-- Account tabs -->
        <div ref="tabsContainer"
             class="relative flex items-center gap-1 p-1 rounded-full bg-zinc-100 dark:bg-white/5 overflow-x-auto">

          <!-- Sliding pill: positioned under the buttons, transform/width transition -->
          <div
              class="absolute top-1 left-0 h-[calc(100%-0.5rem)] rounded-full bg-blue-600 dark:bg-blue-800 shadow-sm
             transition-[transform,width] duration-300 ease-out"
              :style="highlightStyle"
          />

          <button
              v-for="account in accounts"
              :key="account.public_id"
              :ref="(el) => setTabRef(account.public_id, el as Element | null)"
              type="button"
              @click="selectAccount(account.public_id)"
              class="relative z-10 flex items-center gap-2 px-3.5 py-1.5 rounded-full text-sm font-medium
             whitespace-nowrap transition-colors duration-200"
              :class="
        selectedAccountId === account.public_id
          ? 'text-white'
          : 'text-zinc-500 dark:text-zinc-400 hover:text-zinc-700 dark:hover:text-zinc-200'
      "
          >
            {{ account.label }}
          </button>

          <p v-if="accounts.length === 0" class="text-xs text-zinc-400 px-3 py-1.5">
            No accounts
          </p>
        </div>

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
            {{ activeFilterCount }} active{{ activeFilterCount > 1 ? 's' : '' }}
            <LucideDynamicIcon name="x" :size="12"/>
          </button>
        </Transition>
      </div>
    </div>


    <!-- Category chips: single fluid row -->
    <div class="flex flex-col relative group gap-1">
      <div v-if="visibleExpense.length" class="group relative flex items-center gap-2 flex-wrap">
        <span class="block text-sm uppercase text-zinc-400/70 select-none w-14">Expense</span>
        <span class="w-px h-4 bg-zinc-200 dark:bg-white/10 mx-1"/>
        <button
            v-for="group in visibleExpense"
            :key="group.public_id"
            type="button"
            @click="toggleCategoryFilter(group.public_id, $event)"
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

      <div v-if="visibleIncome.length" class="group relative flex items-center gap-2 flex-wrap">
        <span class="block text-sm uppercase text-zinc-400/70 select-none w-14">Income</span>
        <span class="w-px h-4 bg-zinc-200 dark:bg-white/10 mx-1"/>
        <button
            v-for="group in visibleIncome"
            :key="group.public_id"
            type="button"
            @click="toggleCategoryFilter(group.public_id, $event)"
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
      <span class="pointer-events-none absolute -top-10 left-0 text-sm bg-zinc-600/25 px-3 py-1 rounded-3xl
           text-zinc-400 dark:text-zinc-300/80 opacity-0 transition-opacity duration-200 group-hover:opacity-100">
        ⇧ Shift+click to select multiple
      </span>
    </div>
    <div class="group relative flex items-center gap-2 flex-wrap">
      <span class="block text-sm uppercase text-zinc-400/70 select-none w-14">Dates</span>
      <span class="w-px h-4 bg-zinc-200 dark:bg-white/10 mx-1"/>
      <DayCalendar :range="true"
                   v-model:booked-from="transactionStore.bookedFrom"
                   v-model:booked-to="transactionStore.bookedTo"
                   @change="onDateRangeChange"
                   :close-on-select="false"
                   width="12rem"
      />
    </div>

    <div v-if="selectedAccount" class="flex items-center gap-8">
      <span class="block text-sm uppercase text-zinc-400/70 select-none w-14">Balance</span>
      <span class="text-lg font-semibold tabular-nums text-zinc-900 dark:text-white"
      :class="selectedAccount.balance < 0 ? 'text-red-500' : 'text-emerald-700'">
        {{ selectedAccount.balance.toLocaleString('fr-FR', {style: 'currency', currency: selectedAccount.currency}) }}
      </span>
    </div>

    <div class="flex items-center mt-4">
        <span v-if="transactionStore.transactionTotal > 0"
              class="text-md uppercase text-zinc-400 select-none">
          {{ transactionStore.transactionTotal }} transactions
        </span>
    </div>

    <!-- Transactions -->
    <div
        ref="scrollContainer"
        class="flex-1 min-h-0 overflow-y-auto custom-scrollbar rounded-2xl border border-zinc-200 dark:border-white/10
             bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-6 flex flex-col gap-1"
    >
      <div
          v-for="tx in transactions"
          :key="tx.public_id"
          @click="selectTransaction(tx)"
          class="flex items-center justify-between py-3 px-6 duration-100 transition border-b border-zinc-100
          dark:border-white/5 last:border-0 cursor-pointer bg-linear-to-r"
          :class="tx.kind === 'income'
          ? 'hover:bg-[linear-gradient(to_right,transparent_0%,var(--color-emerald-50)_5%,var(--color-emerald-50)_95%,transparent_100%)] dark:hover:bg-[linear-gradient(to_right,transparent_0%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_5%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_95%,transparent_100%)]'
          : 'hover:bg-[linear-gradient(to_right,transparent_0%,var(--color-orange-50)_5%,var(--color-orange-50)_95%,transparent_100%)] dark:hover:bg-[linear-gradient(to_right,transparent_0%,color-mix(in_oklab,var(--color-orange-900)_20%,transparent)_5%,color-mix(in_oklab,var(--color-orange-900)_20%,transparent)_95%,transparent_100%)]'"
      >
        <div class="flex items-center gap-3">
          <LucideDynamicIcon
              :name="tx.category?.icon?.src"
              :size="24"
              :class-name="tx.kind === 'income' ? 'text-emerald-500' : 'text-orange-700'"
          />

          <div class="flex flex-col">
            <span class="text-sm text-zinc-900 dark:text-white">{{ tx.label }}</span>
            <span class="text-xs text-zinc-500 dark:text-zinc-500">
              {{ tx.category?.name }} · {{ `${new Date(tx.booked_on).toDateString()}` }} ·
            </span>
          </div>
        </div>

        <span class="font-mono text-sm tabular-nums"
              :class="tx.kind === 'income' ? 'text-emerald-500 dark:text-emerald-400' : 'text-zinc-900 dark:text-white'"
        >
          {{ tx.kind === 'income' ? '+' : '-' }}{{
            Math.abs(tx.amount).toLocaleString('en-US', {style: 'currency', currency: tx.currency})
          }}
        </span>
      </div>

      <div ref="loadMoreTrigger" class="h-1" aria-hidden="true"/>

      <p v-if="transactions.length === 0" class="text-sm text-zinc-500 dark:text-zinc-400 text-center py-8">
        No transactions matching this filter.
      </p>
    </div>

    <!-- Update transaction Modal -->
    <TransactionDetailModal v-model="detailModalOpen"
                            :transaction="selected"
                            :categories="categories"
                            @update="handleUpdate"
                            @delete="handleDelete"/>
  </div>

</template>

<style scoped>
</style>