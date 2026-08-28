<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import type { TransactionSearchItem } from "@api/transaction.ts"
import { SEARCH_MATCH_BADGE } from "@utils/searchMatchBadges.ts"
import { getLocale } from "@utils/locale.ts"

const props = defineProps<{
  results: TransactionSearchItem[]
  total: number
  isSearching: boolean
  hasSearched: boolean
  query: string
}>()

const emit = defineEmits<{
  select: [item: TransactionSearchItem]
  loadMore: []
}>()

const isInitial = computed(() => !props.query.trim())
const isNoResults = computed(() => props.hasSearched && props.results.length === 0 && !props.isSearching)

const scrollContainer = ref<HTMLElement | null>(null)
const loadMoreTrigger = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null

onMounted(() => {
  observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting) emit("loadMore")
      },
      { root: scrollContainer.value, rootMargin: "150px", threshold: 0.1 },
  )

  if (loadMoreTrigger.value) observer.observe(loadMoreTrigger.value)
})

// The trigger element is unmounted/remounted whenever the template switches
// between the empty states and the results list, so re-observe it whenever
// it (re)appears.
watch(loadMoreTrigger, (el) => {
  if (el && observer) observer.observe(el)
})

onBeforeUnmount(() => observer?.disconnect())

const formatAmount = (amount: number, currency: string) =>
    new Intl.NumberFormat(getLocale(), { style: "currency", currency }).format(amount)

const formatDate = (value: Date | string) =>
    new Intl.DateTimeFormat(getLocale(), { day: "numeric", month: "short", year: "numeric" }).format(
        new Date(value),
    )
</script>

<template>
  <div class="flex flex-col min-h-0 sm:h-full">
    <p class="px-1 pb-2 text-xs font-medium text-zinc-500 dark:text-zinc-400 uppercase tracking-wide">
      Results
      <span v-if="hasSearched && total > 0" class="normal-case font-normal text-zinc-400 dark:text-zinc-500">
        · {{ total }}
      </span>
    </p>

    <div ref="scrollContainer" class="flex-1 min-h-0 overflow-y-auto -mx-1 px-1">
      <!-- Empty: nothing typed yet -->
      <div v-if="isInitial" class="h-full flex flex-col items-center justify-center gap-2 py-10 text-center">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"
             class="text-zinc-300 dark:text-zinc-600">
          <circle cx="11" cy="11" r="7"/>
          <line x1="21" y1="21" x2="16.65" y2="16.65"/>
        </svg>
        <p class="text-sm text-zinc-500 dark:text-zinc-400">Start typing to search your transactions.</p>
        <p class="text-xs text-zinc-400 dark:text-zinc-500 max-w-55">
          Separate multiple criteria with commas, e.g. <span class="font-medium">Courses, 2026-08</span>.
        </p>
      </div>

      <!-- Empty: searched, no match -->
      <div v-else-if="isNoResults" class="h-full flex flex-col items-center justify-center gap-2 py-10 text-center">
        <p class="text-sm text-zinc-500 dark:text-zinc-400">No transactions match “{{ query }}”.</p>
        <p class="text-xs text-zinc-400 dark:text-zinc-500">Try a different term, or use advanced search.</p>
      </div>

      <!-- Results, with infinite scroll -->
      <template v-else>
        <ul class="space-y-0.5">
          <li v-for="item in results" :key="item.public_id"
              class="group flex items-center justify-between gap-3 px-2.5 py-2 rounded-lg cursor-pointer
                     hover:bg-zinc-100 dark:hover:bg-white/5 transition-colors duration-150"
              @click="emit('select', item)">
            <div class="min-w-0 flex-1">
              <p class="text-sm font-medium text-zinc-900 dark:text-white truncate">{{ item.label }}</p>
              <div class="mt-1 flex flex-wrap items-center gap-1">
                <span v-for="field in item.matched_fields" :key="field"
                      class="px-1.5 py-0.5 rounded-md text-[10px] font-medium leading-none"
                      :class="SEARCH_MATCH_BADGE[field].classes">
                  {{ SEARCH_MATCH_BADGE[field].label }}
                </span>
              </div>
            </div>
            <div class="text-right shrink-0">
              <p class="text-sm font-semibold"
                 :class="item.direction === 'expense' ? 'text-red-500' : 'text-emerald-500'">
                {{ item.direction === "expense" ? "-" : "+" }}{{ formatAmount(item.amount, item.currency) }}
              </p>
              <p class="text-xs text-zinc-400 dark:text-zinc-500">{{ formatDate(item.booked_on) }}</p>
            </div>
          </li>
        </ul>

        <!-- Sentinel: fires loadMore when scrolled into view. The store's
             loadMore no-ops once every result has been fetched, so no extra
             guard is needed here. -->
        <div ref="loadMoreTrigger" class="h-px"/>

        <div v-if="isSearching" class="py-3 flex justify-center">
          <div class="h-4 w-4 rounded-full border-2 border-zinc-300 dark:border-zinc-600
                      border-t-royalblue-500 animate-spin"/>
        </div>
      </template>
    </div>
  </div>
</template>