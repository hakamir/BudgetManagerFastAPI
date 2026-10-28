<script setup lang="ts">
import {computed, nextTick, onMounted, ref, watch, watchEffect} from "vue";
import {ArrowLeft, ArrowLeftRight, ChevronLeft, ChevronRight} from "@lucide/vue";
import {useSharingStore} from "@stores/sharing.ts";
import LucideDynamicIcon from "@components/icons/LucideDynamicIcon.vue";
import type {TransactionOut} from "@api/transaction.ts";
import type {SharingGroupOut, SharingPeriodOut} from "@api/sharing.ts";
import type {SharingMemberOut} from "@api/sharing.ts";
import {useRouter} from "vue-router";
import {getLocale} from "@utils/locale.ts";
import {LoaderCircle} from "@lucide/vue";
import {formatDate, formatMoney} from "@utils/format.ts";
import SharingGroupLinkTransactionModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupLinkTransactionModal.vue";
import SharingGroupPeriodCard
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupPeriodCard.vue";
import SharingGroupDeletePeriodModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupDeletePeriodModal.vue";
import SharingGroupIncomeAllocations
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupIncomeAllocations.vue";

const props = defineProps<{ id: string }>();

const sharingStore = useSharingStore();

const router = useRouter();

// Infinite scroll
const loadMoreTrigger = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null
const scrollContainer = ref<HTMLElement | null>(null)

onMounted(async () => {
  if (!sharingStore.sharingGroups.some(g => g.public_id === props.id)) {
    await sharingStore.fetchSharingGroups();
  }
  observer = new IntersectionObserver((entries) => {
        if (!group.value || !selectedPeriod.value) return
        if (entries[0].isIntersecting) {
          sharingStore.fetchTransactionsFromPeriod(group.value.public_id, selectedPeriod.value)
        }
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
});

// Extract group info from id
const group = computed(
    () => sharingStore.sharingGroups.find(g => g.public_id === props.id) as SharingGroupOut | undefined,
);

// Dynamic title
watchEffect(() => {
  document.title = group.value
      ? `Budget Manager – ${group.value.name}`
      : "Budget Manager – Unknown";
});

const selectedPeriodId = ref<string | null>(null);
const periodNavigation = ref<HTMLElement | null>(null);

// Get periods from group
const periods = computed<SharingPeriodOut[]>(() => {
  if (!group.value) return [];

  const source = group.value.periods ?? [];

  const allPeriods = [...source];

  return [...new Map(allPeriods.map(p => [p.public_id, p])).values()]
      .sort((a, b) => a.starts_on.localeCompare(b.starts_on));
});

const selectedPeriod = computed(() => periods.value.find(p => p.public_id === selectedPeriodId.value) ?? null);

// List of transactions for the selected period
const selectedTransactions = computed(() => {
  if (!selectedPeriodId.value) return null;
  return sharingStore.periodTransactions[selectedPeriodId.value] ?? null;
});

const myBalance = computed(() => {
  if (!selectedPeriod.value || !group.value) return null;

  const me = group.value.members.find(member => member.is_me);
  if (!me) return null;

  return selectedPeriod.value.balances?.find(balance => balance.user_public_id === me.user_public_id) ?? null;
});

watch(periods, async (list) => {
      if (!periods || !group.value) return;
      if (!list.length) {
        selectedPeriodId.value = null;
        return;
      }

      // Keep the selection if the period still exists.
      if (list.some(p => p.public_id === selectedPeriodId.value)) return;

      const current = sharingStore.getCurrentPeriod(group.value);
      selectedPeriodId.value = current && list.some(p => p.public_id === current.public_id)
          ? current.public_id
          : list[list.length - 1].public_id;

      await nextTick();
      scrollSelectedPeriodIntoView();
    },
    {immediate: true},
);

watch(selectedPeriod, async (period) => {
  if (!period || !group.value) return;
  await sharingStore.fetchTransactionsFromPeriod(group.value.public_id, period, 15, true);
});

const selectPeriod = (period: SharingPeriodOut) => {
  selectedPeriodId.value = period.public_id;
  scrollSelectedPeriodIntoView();
};

const handleNewPeriod = async () => {
  if (!group.value) return;
  await sharingStore.addNewPeriod(group.value.public_id);
  await sharingStore.fetchSharingGroups();
  await sharingStore.fetchTransactionsFromPeriod(group.value.public_id, selectedPeriod.value!, 15, true)
}

const isDeletePeriodModalOpen = ref(false);
const selectedPeriodToDelete = ref<SharingPeriodOut | null>(null);

const handleDeletePeriod = (period: SharingPeriodOut) => {
  isDeletePeriodModalOpen.value = true;
  selectedPeriodToDelete.value = period;
}

const onDeletePeriod = async () => {
  if (!group.value || !selectedPeriodToDelete.value) return;
  await sharingStore.deletePeriod(group.value.public_id, selectedPeriodToDelete.value.public_id);
  selectedPeriodToDelete.value = null;
  await sharingStore.fetchSharingGroups();
  await sharingStore.fetchTransactionsFromPeriod(group.value.public_id, selectedPeriod.value!, 15, true)
}

const scrollSelectedPeriodIntoView = () => {
  nextTick(() => {
    const selected = periodNavigation.value?.querySelector<HTMLElement>(
        `[data-period-id="${selectedPeriodId.value}"]`,
    );

    selected?.scrollIntoView({
      behavior: "smooth",
      block: "nearest",
      inline: "center",
    });
  });
};

const scrollPeriods = (direction: "left" | "right") => {
  periodNavigation.value?.scrollBy({
    left: direction === "left" ? -240 : 240,
    behavior: "smooth",
  });
};

const goBack = () => router.push({name: "dashboard-shared-overview"});

const formatPeriod = (period: SharingPeriodOut) => {
  const start = new Date(`${period.starts_on}T12:00:00`);
  return start.toLocaleDateString(getLocale(), {
    month: "long",
    year: "numeric",
  });
};

const formatDateRange = (period: SharingPeriodOut) => {
  const start = new Date(`${period.starts_on}T12:00:00`);
  const end = new Date(`${period.ends_on}T12:00:00`);
  const options: Intl.DateTimeFormatOptions = {day: "numeric", month: "short", year: "numeric"};

  return `${start.toLocaleDateString(getLocale(), options)} – ${end.toLocaleDateString(getLocale(), options)}`;
};

const statusLabel = (status: string) => {
  switch (status) {
    case "open":
      return "Open";
    case "closed":
      return "Closed";
    case "settled":
      return "Settled";
    default:
      return status;
  }
};

const statusClass = (status: string) => {
  switch (status) {
    case "open":
      return "bg-emerald-500/10 text-emerald-400 border-emerald-500/20";
    case "closed":
      return "bg-amber-500/10 text-amber-400 border-amber-500/20";
    case "settled":
      return "bg-zinc-500/10 text-zinc-400 border-zinc-500/20";
    default:
      return "bg-white/5 text-zinc-400 border-white/10";
  }
};

const groupedTransactions = computed(() => {
  const transactions = selectedTransactions.value?.items ?? [];
  const groups = new Map<string, TransactionOut[]>();

  for (const transaction of transactions) {
    const date = transaction.booked_on.toString();

    if (!groups.has(date)) groups.set(date, []);
    groups.get(date)!.push(transaction);
  }

  return [...groups.entries()]
      .sort(([a], [b]) => b.localeCompare(a))
      .map(([date, items]) => ({
        date,
        items: items.sort((a, b) => b.booked_on.toString().localeCompare(a.booked_on.toString())),
      }));
});

const transactionSign = (transaction: TransactionOut): "+" | "-" | "" => {
  if (transaction.kind === "income") return "+";
  if (transaction.kind === "expense") return "-";
  return "";
};

const getMemberName = (member: SharingMemberOut | undefined) => {
  if (!member) return "Unknown user";

  const name = [member.first_name, member.last_name].filter(Boolean).join(" ");
  return name || "Unknown user";
};

const getInitials = (member: SharingMemberOut) => {
  const initials = `${member.first_name?.charAt(0) ?? ""}${member.last_name?.charAt(0) ?? ""}`;
  return initials.toUpperCase() || "?";
};

const getMember = (userPublicId: string | null) => {
  if (!userPublicId) return undefined;

  return group.value?.members?.find((member) => member.user_public_id === userPublicId);
};

// --- Link transaction Modal
const isLinkTransactionsModalOpen = ref(false);

const onLinkTransactions = () => {
  isLinkTransactionsModalOpen.value = true;
}

const handleLinkTransactions = async (publicIds: string[]) => {
  if (!group.value) return;
  await sharingStore.linkTransactions(group.value.public_id, publicIds)
  await sharingStore.fetchSharingGroups();
  await sharingStore.fetchTransactionsFromPeriod(group.value.public_id, selectedPeriod.value!, 15, true)
}

const handleUnlinkTransactions = async (publicIds: string[]) => {
  if (!group.value) return;
  await sharingStore.unlinkTransactions(group.value.public_id, publicIds)
  await sharingStore.fetchSharingGroups();
  await sharingStore.fetchTransactionsFromPeriod(group.value.public_id, selectedPeriod.value!, 15, true)
}
</script>

<template>
  <div class="flex h-full min-h-0 flex-col gap-6">
    <!-- Header -->
    <div class="flex items-center gap-3">
      <button
          type="button"
          @click="goBack"
          class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-zinc-200 bg-white
          text-zinc-600 transition hover:bg-zinc-100 dark:border-white/10 dark:bg-white/5 dark:text-zinc-300
          dark:hover:bg-white/10"
      >
        <ArrowLeft :size="16"/>
      </button>

      <div class="min-w-0">
        <p class="text-xs font-medium uppercase tracking-wider text-zinc-500">
          Sharing group
        </p>
        <h1 class="truncate text-xl font-semibold text-zinc-900 dark:text-white">
          {{ group?.name ?? "Loading..." }}
        </h1>
      </div>
    </div>

    <template v-if="group">
      <!-- Period navigation -->
      <section class="flex min-w-0 flex-col gap-3">
        <div class="flex items-center justify-between gap-3">
          <h2 class="text-sm font-semibold text-zinc-800 dark:text-zinc-200">
            Périodes
          </h2>

          <div class="flex items-center gap-1">
            <button
                type="button"
                @click="scrollPeriods('left')"
                class="flex h-8 w-8 items-center justify-center rounded-lg
                     text-zinc-500 transition hover:bg-zinc-100
                     dark:text-zinc-400 dark:hover:bg-white/10"
            >
              <ChevronLeft :size="18"/>
            </button>
            <button
                type="button"
                @click="scrollPeriods('right')"
                class="flex h-8 w-8 items-center justify-center rounded-lg
                     text-zinc-500 transition hover:bg-zinc-100
                     dark:text-zinc-400 dark:hover:bg-white/10"
            >
              <ChevronRight :size="18"/>
            </button>
          </div>
        </div>

        <div
            v-if="periods.length"
            ref="periodNavigation"
            class="flex snap-x gap-3 overflow-x-auto pb-2 custom-scrollbar"
        >
          <div class="flex gap-3 py-3">
            <template v-for="period in periods" :key="period.public_id">
              <SharingGroupPeriodCard :period="period"
                                      :selectedPeriodId="selectedPeriodId"
                                      :format-period="formatPeriod"
                                      :format-date-range="formatDateRange"
                                      :status-class="statusClass"
                                      :status-label="statusLabel"
                                      @select="selectPeriod"
                                      @delete="handleDeletePeriod"/>
            </template>
            <SharingGroupPeriodCard new_period @new="handleNewPeriod"/>
          </div>
        </div>

        <p v-else class="text-sm text-zinc-500 dark:text-zinc-400">
          No period available.
        </p>
      </section>

      <template v-if="selectedPeriod">
        <!-- Selected period heading -->
        <section class="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 class="text-lg font-semibold capitalize text-zinc-900 dark:text-white">
              {{ formatPeriod(selectedPeriod) }}
            </h2>
            <p class="mt-1 text-sm text-zinc-500 dark:text-zinc-400">
              {{ formatDateRange(selectedPeriod) }}
            </p>
          </div>

          <span
              class="inline-flex rounded-full border px-3 py-1 text-xs font-medium"
              :class="statusClass(selectedPeriod.status)"
          >
            {{ statusLabel(selectedPeriod.status) }}
          </span>
        </section>

        <!-- My balance summary -->
        <section v-if="myBalance" class="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div class="rounded-2xl border border-zinc-200 bg-white/70 p-4 dark:border-white/10 dark:bg-zinc-900/70">
            <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">
              Paid by me
            </p>
            <p class="mt-2 text-lg font-semibold tabular-nums text-zinc-900 dark:text-white">
              {{ formatMoney(Number(myBalance.paid_amount)) }}
            </p>
          </div>

          <div class="rounded-2xl border border-zinc-200 bg-white/70 p-4 dark:border-white/10 dark:bg-zinc-900/70">
            <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">
              Due
            </p>
            <p class="mt-2 text-lg font-semibold tabular-nums text-zinc-900 dark:text-white">
              {{ formatMoney(Number(myBalance.due_amount)) }}
            </p>
          </div>

          <div class="rounded-2xl border border-zinc-200 bg-white/70 p-4 dark:border-white/10 dark:bg-zinc-900/70">
            <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">
              My balance
            </p>
            <p
                class="mt-2 text-lg font-semibold tabular-nums"
                :class="Number(myBalance.net_amount) < 0
                ? 'text-orange-500'
                : Number(myBalance.net_amount) > 0
                  ? 'text-emerald-500'
                  : 'text-zinc-900 dark:text-white'"
            >
              {{ formatMoney(Number(myBalance.net_amount)) }}
            </p>
          </div>
        </section>

        <div class="grid min-h-0 flex-1 grid-cols-1 gap-6 lg:grid-cols-2">
          <!-- Incomes allocated to the period -->
          <SharingGroupIncomeAllocations :group="group"
                                         :period="selectedPeriod"
                                         :get-member="getMember"
                                         :get-member-name="getMemberName"
                                         :get-initials="getInitials"/>

          <!-- Expenses -->
          <section class="flex min-h-0 flex-1 flex-col gap-3">
            <div class="flex min-h-9 items-center justify-between gap-3">
              <div class="flex gap-3 items-center">
                <h2 class="text-sm font-semibold text-zinc-800 dark:text-zinc-200">
                  Expenses
                </h2>
                <span
                    v-if="selectedTransactions?.loaded"
                    class="text-xs tabular-nums text-zinc-500"
                >
                {{ selectedTransactions.total }}
                {{ selectedTransactions.total > 1 ? "expenses" : "expense" }}
              </span>
              </div>
              <button
                  @click="onLinkTransactions"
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
              <div v-if="selectedTransactions?.loading && !selectedTransactions.items.length"
                   class="flex items-center justify-center gap-2 py-10 text-sm text-zinc-500">
                <LoaderCircle class="animate-spin"/>
                Loading transactions...
              </div>

              <p v-else-if="selectedTransactions?.error" class="py-8 text-center text-sm text-rose-400">
                {{ selectedTransactions.error }}
              </p>

              <p v-else-if="selectedTransactions?.loaded && !selectedTransactions.items.length"
                 class="py-10 text-center text-sm text-zinc-500 dark:text-zinc-400">
                No transaction for this period.
              </p>

              <div v-else-if="selectedTransactions?.items.length" class="flex flex-col gap-5">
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
        </div>
      </template>
    </template>

    <p v-else class="py-10 text-center text-sm text-zinc-500 dark:text-zinc-400">
      Loading group...
    </p>
    <SharingGroupLinkTransactionModal v-model="isLinkTransactionsModalOpen"
                                      :group="group"
                                      @link="handleLinkTransactions"
                                      @unlink="handleUnlinkTransactions"/>
    <SharingGroupDeletePeriodModal v-if="selectedPeriodToDelete"
                                   :format-period="formatPeriod"
                                   v-model="isDeletePeriodModalOpen"
                                   :period="selectedPeriodToDelete"
                                   @delete="onDeletePeriod"/>

  </div>
</template>
