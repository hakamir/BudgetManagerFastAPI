<script setup lang="ts">
import useRecurringStore, {type RecurringTransactionView} from "@stores/recurring.ts";
import {computed, onMounted, onUnmounted, ref, watch} from "vue";
import {useAccountStore} from "@stores/account.ts";
import {useCategoryStore} from "@stores/category.ts";
import {getLocale} from "@utils/locale.ts";
import type {
  RecurrenceUnit,
  RecurringRevision,
  RecurringTransactionCreate,
} from "@api/recurring.ts";
import LucideDynamicIcon from "@components/icons/LucideDynamicIcon.vue";
import RecurringCreateModal from "@views/dashboard/recurring/components/RecurringCreateModal.vue";
import RecurringDetailModal from "@views/dashboard/recurring/components/RecurringDetailModal.vue";
import type {CategoryGroupsWithCategoriesByTransactionType} from "@api/category.ts";

const accountStore = useAccountStore()
const recurringStore = useRecurringStore()
const categoryStore = useCategoryStore()

const isAddModalOpen = ref(false)

const onRecurringSubmit = async (payload: RecurringTransactionCreate) => {
  await recurringStore.createRecurring(payload)
}

const refreshSelectedRecurring = async () => {
  if (!selectedRecurring.value) return

  await recurringStore.fetchRecurringList()

  const updatedRecurring = recurringStore.recurring.find(item => item.public_id === selectedRecurring.value?.public_id)

  if (!updatedRecurring) {
    detailModalOpen.value = false
    return
  }

  selectedRecurring.value = updatedRecurring

  await recurringStore.fetchRecurringRevisionList(updatedRecurring.public_id)
  recurringRevisions.value = recurringStore.recurringRevision
}

const categories = computed(() => categoryStore.getAllCategories() as CategoryGroupsWithCategoriesByTransactionType)

// --- INFINITE SCROLL ----------------------------------------------------------------- //

/**
 * Sentinel element placed at the bottom of the transaction list.
 *
 * When this element enters the visible area of the scroll container,
 * the IntersectionObserver triggers the loading of additional transactions.
 */
const loadMoreTrigger = ref<HTMLElement | null>(null)

/**
 * Observer used to detect when the user reaches the bottom of the list.
 *
 * Stored in a variable so it can be properly disconnected when
 * the component is unmounted.
 */
let observer: IntersectionObserver | null = null

/**
 * Scrollable container containing the transaction list.
 *
 * This element is used as the IntersectionObserver root instead
 * of the browser viewport.
 */
const scrollContainer = ref<HTMLElement | null>(null)

onMounted(async () => {
  // Accounts must be loaded first, so the transaction filter can
  // be initialized with the first available account.
  // Without this, all transactions from all accounts will appear on the list
  await accountStore.fetchUserAccounts()
  if (accountStore.accounts.length > 0) {
    await recurringStore.setAccountFilter(accountStore.accounts[0].public_id)
  }
  // Categories are required for both display and transaction filtering.
  await categoryStore.fetchCategoryTree()

  /**
   * Observe the sentinel placed at the bottom of the transaction list.
   *
   * rootMargin triggers the loading before the user actually reaches
   * the bottom of the list, avoiding a visible loading delay.
   */
  observer = new IntersectionObserver((entries) => {
        if (entries[0].isIntersecting) {
          recurringStore.fetchRecurringList()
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
})

onUnmounted(() => {
  // Disconnect observer to prevent memory leaks and callbacks
  // from running after the component has been destroyed.
  observer?.disconnect()
})

const recurring = computed(() => recurringStore.recurring ?? [])

const formatInterval = (count: number, unit: RecurrenceUnit): string => {
  const units: Record<RecurrenceUnit, string> = {
    day: 'day',
    week: 'week',
    month: 'month',
    year: 'year',
  }

  if (count === 1) {
    return `Every ${units[unit]}`
  }

  return `Every ${count} ${units[unit]}s`
}

const formatGroupDate = (date: string) => {
  const [year, month, day] = date.split('-').map(Number)

  const value = new Date(year, month - 1, day)
  const today = new Date()
  const yesterday = new Date()

  today.setHours(0, 0, 0, 0)
  yesterday.setDate(yesterday.getDate() - 1)
  yesterday.setHours(0, 0, 0, 0)
  value.setHours(0, 0, 0, 0)

  if (value.getTime() === today.getTime()) {
    return "Today"
  }

  if (value.getTime() === yesterday.getTime()) {
    return "Yesterday"
  }

  return value.toLocaleDateString('en-US', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

const selectedRecurring = ref<RecurringTransactionView>()
const recurringRevisions = ref<RecurringRevision[]>([])
const detailModalOpen = ref(false)

const selectRecurring = async (item: RecurringTransactionView) => {
  await recurringStore.fetchRecurringRevisionList(item.public_id)
  recurringRevisions.value = recurringStore.recurringRevision
  selectedRecurring.value = item
  detailModalOpen.value = true
}

watch(detailModalOpen, (isOpen) => {
  if (!isOpen) {
    selectedRecurring.value = undefined
    recurringRevisions.value = []
  }
});
</script>

<template>
  <div class="flex flex-col gap-6">
    <!-- Header -->
    <div class="flex items-center justify-between">
      <div>
        <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">
          Recurring costs
        </h1>
        <p class="mt-1 text-sm text-zinc-500 dark:text-zinc-400">
          Manage your recurring transactions and subscriptions
        </p>
      </div>

      <button @click="isAddModalOpen = true"
              class="rounded-full bg-royalblue-500 px-4 py-2 text-sm font-medium text-white
               transition-colors duration-200 hover:bg-royalblue-600"
      >
        + Add Recurring
      </button>
    </div>

    <!-- List -->
    <div ref="scrollContainer"
         class="flex-1 min-h-196 overflow-y-auto custom-scrollbar rounded-2xl
             border border-zinc-200 bg-white/70 p-3 shadow-xl backdrop-blur-xl
             dark:border-white/10 dark:bg-zinc-900/70 lg:p-5"
    >
      <div v-for="item in recurring"
           :key="item.public_id"
           @click="selectRecurring(item)"
           class="group flex items-center justify-between gap-6 rounded-xl border-b
               border-zinc-100 px-3 py-4 transition-colors duration-150
               last:border-0 hover:bg-zinc-50/80 dark:border-white/5
               dark:hover:bg-white/3 cursor-pointer"
      >
        <!-- Left -->
        <div class="flex min-w-0 items-center gap-4">
          <!-- Icon -->
          <div class="flex size-11 shrink-0 items-center justify-center rounded-xl bg-zinc-100 dark:bg-white/5">
            <LucideDynamicIcon
                :name=" item.kind !== 'transfer'
                  ? item.category?.icon?.src
                  : 'arrow-right-left'"
                :size="22"
                :class-name="
                item.kind === 'income'
                  ? 'text-emerald-500'
                  : item.kind === 'expense'
                    ? 'text-orange-700'
                    : 'text-sky-500'"
            />
          </div>

          <!-- Information -->
          <div class="min-w-0">
            <!-- Main line -->
            <div class="flex flex-wrap items-center gap-x-2 gap-y-1">
              <span class="truncate text-sm font-medium text-zinc-900 dark:text-white">
                {{ item.label }}
              </span>

              <span v-if="item.is_active"
                    class="rounded-full bg-violet-100 px-2 py-0.5 text-[11px] font-medium
                       text-violet-700 dark:bg-violet-500/15 dark:text-violet-300">
                Active
              </span>

              <span v-else class="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium
                       text-zinc-500 dark:bg-white/5 dark:text-zinc-400">
                Inactive
              </span>
            </div>

            <!-- Recurrence -->
            <div class="mt-1 flex flex-wrap items-center gap-x-2 text-xs">
              <span class="font-medium text-zinc-600 dark:text-zinc-300">{{
                  formatInterval(item.interval_count, item.interval_unit)
                }}</span>
              <span class="text-zinc-300 dark:text-zinc-700">·</span>
              <span class="text-zinc-500 dark:text-zinc-400">Next {{ formatGroupDate(item.next_run_on) }}</span>
            </div>

            <!-- Metadata -->
            <div class="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-zinc-400 dark:text-zinc-500">
              <span>Since {{ formatGroupDate(item.start_date) }}</span>

              <template v-if="item.end_date">
                <span class="text-zinc-300 dark:text-zinc-700">·</span>
                <span>Until {{ formatGroupDate(item.end_date) }}</span>
              </template>

              <template v-if="item.last_generated_on">
                <span class="text-zinc-300 dark:text-zinc-700">·</span>
                <span>Last {{ formatGroupDate(item.last_generated_on) }}</span>
              </template>
            </div>
          </div>
        </div>

        <!-- Amount -->
        <div class="shrink-0 text-right">
          <span class="font-mono text-sm font-medium tabular-nums text-zinc-900 dark:text-white">
            {{
              Number(item.accounts[0]?.amount).toLocaleString(getLocale(), {
                style: 'currency',
                currency: item.currency
              })
            }}
          </span>

          <div class="mt-1 text-[11px] text-zinc-400 dark:text-zinc-500">
            {{ item.currency }}
          </div>
        </div>
      </div>

      <!-- Empty state -->
      <div v-if="!recurring.length"
           class="flex min-h-64 flex-col items-center justify-center px-6 text-center">
        <div class="mb-4 flex size-12 items-center justify-center rounded-full bg-zinc-100 dark:bg-white/5">
          <LucideDynamicIcon
              name="repeat"
              :size="22"
              class-name="text-zinc-400"
          />
        </div>

        <p class="text-sm font-medium text-zinc-900 dark:text-white">No recurring transactions</p>

        <p class="mt-1 max-w-sm text-xs text-zinc-500 dark:text-zinc-400">
          Add a recurring transaction to automatically track your regular expenses
          and income.
        </p>
      </div>
    </div>

    <RecurringCreateModal
        v-model="isAddModalOpen"
        :categories="categories"
        @submit="onRecurringSubmit"
    />
    <RecurringDetailModal
        v-model="detailModalOpen"
        :categories="categories"
        :recurring="selectedRecurring"
        :revisions="recurringRevisions"
        @refresh="refreshSelectedRecurring"
    />
  </div>
</template>

<style scoped></style>