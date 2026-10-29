<script setup lang="ts">
import {computed, onBeforeUnmount, onMounted, ref, watch} from "vue";
import {ArrowLeftRight, LoaderCircle} from "@lucide/vue";
import type {SharingGroupOut, SharingMemberOut, SharingPeriodOut} from "@api/sharing.ts";
import type {TransactionOut} from "@api/transaction.ts";
import {useSharingStore} from "@stores/sharing.ts";
import LucideDynamicIcon from "@components/icons/LucideDynamicIcon.vue";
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

const transactions = computed(() => sharingStore.periodTransactions[props.period.public_id] ?? null)

const fetchTransactions = async (reset: boolean = false) => {
  error.value = ''
  try {
    await sharingStore.fetchTransactionsFromPeriod(props.group.public_id, props.period, 15, reset)
  } catch {
    error.value = 'Unable to load the expenses of this period.'
  }
}

// Infinite scroll
const loadMoreTrigger = ref<HTMLElement | null>(null)
const scrollContainer = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null

onMounted(() => {
  observer = new IntersectionObserver((entries) => {
        if (entries[0].isIntersecting && transactions.value?.loaded) fetchTransactions()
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

watch(() => props.period.public_id, () => fetchTransactions(true), {immediate: true})

const groupedTransactions = computed(() => {
  const groups = new Map<string, TransactionOut[]>();

  for (const transaction of transactions.value?.items ?? []) {
    const date = transaction.booked_on.toString();

    if (!groups.has(date)) groups.set(date, []);
    groups.get(date)!.push(transaction);
  }

  return [...groups.entries()]
      .sort(([a], [b]) => b.localeCompare(a))
      .map(([date, items]) => ({date, items}));
});

const transactionSign = (transaction: TransactionOut): "+" | "-" | "" => {
  if (transaction.kind === "income") return "+";
  if (transaction.kind === "expense") return "-";
  return "";
};
</script>

<template>
  <section class="flex min-h-0 flex-1 flex-col gap-3">
    <div class="flex min-h-9 items-center justify-between gap-3">
      <div class="flex gap-3 items-center">
        <h2 class="text-sm font-semibold text-zinc-800 dark:text-zinc-200">
          Expenses
        </h2>
        <span v-if="transactions?.loaded" class="text-xs tabular-nums text-zinc-500">
          {{ transactions.total }}
          {{ transactions.total > 1 ? "expenses" : "expense" }}
        </span>
      </div>
      <button
          @click="emit('link')"
          class="relative overflow-hidden rounded-full px-5 py-2 text-sm font-medium text-white
             bg-linear-to-r from-royalblue-600 to-red-600 shadow-sm transition duration-200
             hover:brightness-110"
      >
        <span class="relative z-10">Link</span>
        <span class="mx-2 inline-block h-3.5 w-px translate-y-0.5 bg-white/40"></span>
        <span class="relative z-10">Unlink</span>
      </button>
    </div>

    <div ref="scrollContainer"
         class="flex-1 min-h-120 overflow-y-auto custom-scrollbar rounded-2xl border border-zinc-200
         dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-3 lg:p-6">
      <div v-if="transactions?.loading && !transactions.items.length"
           class="flex items-center justify-center gap-2 py-10 text-sm text-zinc-500">
        <LoaderCircle class="animate-spin"/>
        Loading transactions...
      </div>

      <p v-else-if="error" class="py-8 text-center text-sm text-rose-400">
        {{ error }}
      </p>

      <p v-else-if="transactions?.loaded && !transactions.items.length"
         class="py-10 text-center text-sm text-zinc-500 dark:text-zinc-400">
        No transaction for this period.
      </p>

      <div v-else-if="transactions?.items.length" class="flex flex-col gap-5">
        <div v-for="day in groupedTransactions" :key="day.date">
          <div class="mb-2 flex items-center gap-3 px-2">
            <span class="whitespace-nowrap text-xs font-semibold uppercase tracking-wide text-zinc-500">
              {{ formatDate(day.date) }}
            </span>
            <div class="h-px flex-1 bg-zinc-200 dark:bg-white/10"/>
          </div>

          <div class="flex flex-col">
            <div
                v-for="transaction in day.items"
                :key="transaction.public_id"
                class="flex items-center justify-between gap-3 rounded-xl px-3 py-3 transition
                     hover:bg-zinc-100 dark:hover:bg-white/5"
            >
              <div class="flex min-w-0 items-center gap-3">
                <LucideDynamicIcon
                    v-if="transaction.kind !== 'transfer' && transaction.category?.icon?.src"
                    :name="transaction.category.icon.src"
                    :size="21"
                    :class-name="transaction.kind === 'income' ? 'text-emerald-500' : 'text-orange-500'"
                />
                <ArrowLeftRight v-else :size="21" class="shrink-0 text-sky-500"/>

                <div class="min-w-0">
                  <p class="truncate text-sm font-medium text-zinc-900 dark:text-white">
                    {{ transaction.label }}
                  </p>

                  <div class="mt-1 flex items-center gap-1.5">
                    <template v-if="getMember(transaction.paid_by_user_public_id)">
                      <div class="flex h-4 w-4 shrink-0 items-center justify-center overflow-hidden rounded-full
                           bg-zinc-200 text-[8px] font-semibold text-zinc-600 dark:bg-zinc-700 dark:text-zinc-300">
                        <img v-if="getMember(transaction.paid_by_user_public_id)?.avatar_url"
                             :src="getMember(transaction.paid_by_user_public_id)!.avatar_url!"
                             :alt="getMemberName(getMember(transaction.paid_by_user_public_id))"
                             class="h-full w-full object-cover">

                        <span v-else>{{ getInitials(getMember(transaction.paid_by_user_public_id)!) }}</span>
                      </div>

                      <span class="truncate text-xs text-zinc-500 dark:text-zinc-400">
                        Paid by {{ getMemberName(getMember(transaction.paid_by_user_public_id)) }}
                      </span>
                    </template>

                    <span v-else class="text-xs text-zinc-500 dark:text-zinc-400">
                      Payer unknown
                    </span>

                    <span v-if="transaction.category" class="text-xs text-zinc-400 dark:text-zinc-600">
                      · {{ transaction.category.name }}
                    </span>
                  </div>
                </div>
              </div>

              <span class="shrink-0 text-sm font-semibold tabular-nums"
                    :class="transaction.kind === 'income' ? 'text-emerald-500' : 'text-zinc-900 dark:text-zinc-100'">
                {{ transactionSign(transaction) }}
                {{
                  formatMoney(Math.abs(Number(transaction.amount)), {
                    locale: getLocale(),
                    currency: transaction.currency
                  })
                }}
              </span>
            </div>
          </div>
        </div>
      </div>

      <div ref="loadMoreTrigger" class="h-1" aria-hidden="true"/>
    </div>
  </section>
</template>
