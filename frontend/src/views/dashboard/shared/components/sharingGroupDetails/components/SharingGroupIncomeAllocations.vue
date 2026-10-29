<script setup lang="ts">
import {computed, onBeforeUnmount, onMounted, ref, watch} from "vue";
import {LoaderCircle, Wallet} from "@lucide/vue";
import type {SharingGroupOut, SharingIncomeAllocationOut, SharingMemberOut, SharingPeriodOut} from "@api/sharing.ts";
import {useSharingStore} from "@stores/sharing.ts";
import {formatDate, formatMoney} from "@utils/format.ts";
import {getLocale} from "@utils/locale.ts";

const props = defineProps<{
  group: SharingGroupOut
  period: SharingPeriodOut
  getMember: (userPublicId: string | null) => SharingMemberOut | undefined
  getMemberName: (member: SharingMemberOut | undefined) => string
  getInitials: (member: SharingMemberOut) => string
}>()

const emit = defineEmits<{
  link: []
}>()

const sharingStore = useSharingStore();

const error = ref('')

const allocations = computed(() => sharingStore.periodAllocations[props.period.public_id] ?? null)

const isProrata = computed(() => props.group.current_terms?.split_mode === 'income_prorata')

const fetchAllocations = async (reset: boolean = false) => {
  error.value = ''
  try {
    await sharingStore.listIncomeAllocations(props.group.public_id, props.period, 15, reset)
  } catch {
    error.value = 'Unable to load the incomes of this period.'
  }
}

// Infinite scroll
const loadMoreTrigger = ref<HTMLElement | null>(null)
const scrollContainer = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null

onMounted(() => {
  observer = new IntersectionObserver((entries) => {
        if (entries[0].isIntersecting && allocations.value?.loaded) fetchAllocations()
      },
      {
        root: scrollContainer.value,
        rootMargin: '10px',
        threshold: 0.1,
      }
  )

  if (loadMoreTrigger.value) {
    observer.observe(loadMoreTrigger.value)
  }
})

onBeforeUnmount(() => observer?.disconnect())

watch(() => props.period.public_id, () => fetchAllocations(true), {immediate: true})

const groupedAllocations = computed(() => {
  const groups = new Map<string, SharingIncomeAllocationOut[]>();

  for (const allocation of allocations.value?.items ?? []) {
    if (!groups.has(allocation.booked_on)) groups.set(allocation.booked_on, []);
    groups.get(allocation.booked_on)!.push(allocation);
  }

  return [...groups.entries()]
      .sort(([a], [b]) => b.localeCompare(a))
      .map(([date, items]) => ({date, items}));
});

const money = (value: number | string) => formatMoney(Number(value), {
  locale: getLocale(),
  currency: props.group.currency,
})
</script>

<template>
  <section class="flex min-h-0 flex-1 flex-col gap-3">
    <div class="flex min-h-9 items-center justify-between gap-3">
      <div class="flex gap-3 items-center">
        <h2 class="text-sm font-semibold text-zinc-800 dark:text-zinc-200">
          Incomes
        </h2>
        <span v-if="allocations?.loaded" class="text-xs tabular-nums text-zinc-500">
          {{ allocations.total }}
          {{ allocations.total > 1 ? "incomes" : "income" }}
        </span>
      </div>
      <button
          @click="emit('link')"
          class="relative overflow-hidden rounded-full px-5 py-2 text-sm font-medium text-white
             bg-linear-to-r bg-royalblue-500 shadow-sm transition duration-200
             hover:brightness-110"
      >
        <span class="relative z-10">Link incomes</span>
      </button>
    </div>

    <div ref="scrollContainer"
         class="flex-1 min-h-120 overflow-y-auto custom-scrollbar rounded-2xl border border-zinc-200
         dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-3 lg:p-6">
      <p v-if="!isProrata" class="mb-3 px-2 text-xs text-zinc-500 dark:text-zinc-400">
        Incomes only weigh in the split when the group rules are income prorata.
      </p>

      <div v-if="allocations?.loading && !allocations.items.length"
           class="flex items-center justify-center gap-2 py-10 text-sm text-zinc-500">
        <LoaderCircle class="animate-spin"/>
        Loading incomes...
      </div>

      <p v-else-if="error" class="py-8 text-center text-sm text-rose-400">
        {{ error }}
      </p>

      <p v-else-if="allocations?.loaded && !allocations.items.length"
         class="py-10 text-center text-sm text-zinc-500 dark:text-zinc-400">
        No income for this period.
      </p>

      <div v-else-if="allocations?.items.length" class="flex flex-col gap-5">
        <div v-for="day in groupedAllocations" :key="day.date">
          <div class="mb-2 flex items-center gap-3 px-2">
            <span class="whitespace-nowrap text-xs font-semibold uppercase tracking-wide text-zinc-500">
              {{ formatDate(day.date) }}
            </span>
            <div class="h-px flex-1 bg-zinc-200 dark:bg-white/10"/>
          </div>

          <div class="flex flex-col">
            <div
                v-for="allocation in day.items"
                :key="allocation.transaction_public_id"
                class="flex items-center justify-between gap-3 rounded-xl px-3 py-3 transition
                     hover:bg-zinc-100 dark:hover:bg-white/5"
            >
              <div class="flex min-w-0 items-center gap-3">
                <Wallet :size="21" class="shrink-0 text-emerald-500"/>

                <div class="min-w-0">
                  <p class="truncate text-sm font-medium text-zinc-900 dark:text-white">
                    {{ allocation.label }}
                  </p>

                  <div class="mt-1 flex items-center gap-1.5">
                    <template v-if="getMember(allocation.user_public_id)">
                      <div class="flex h-4 w-4 shrink-0 items-center justify-center overflow-hidden rounded-full
                           bg-zinc-200 text-[8px] font-semibold text-zinc-600 dark:bg-zinc-700 dark:text-zinc-300">
                        <img v-if="getMember(allocation.user_public_id)?.avatar_url"
                             :src="getMember(allocation.user_public_id)!.avatar_url!"
                             :alt="getMemberName(getMember(allocation.user_public_id))"
                             class="h-full w-full object-cover">

                        <span v-else>{{ getInitials(getMember(allocation.user_public_id)!) }}</span>
                      </div>

                      <span class="truncate text-xs text-zinc-500 dark:text-zinc-400">
                        Received by {{ getMemberName(getMember(allocation.user_public_id)) }}
                      </span>
                    </template>

                    <span v-else class="text-xs text-zinc-500 dark:text-zinc-400">
                      Member unknown
                    </span>
                  </div>
                </div>
              </div>

              <div class="shrink-0 text-right">
                <p class="text-sm font-semibold tabular-nums text-emerald-500">
                  + {{ money(allocation.amount) }}
                </p>
                <p v-if="Number(allocation.amount) !== Number(allocation.income_amount)"
                   class="mt-1 text-xs tabular-nums text-zinc-500 dark:text-zinc-400">
                  of {{ money(allocation.income_amount) }}
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div ref="loadMoreTrigger" class="h-1" aria-hidden="true"/>
    </div>
  </section>
</template>
