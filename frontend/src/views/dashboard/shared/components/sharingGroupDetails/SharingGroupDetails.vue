<script setup lang="ts">
import {computed, nextTick, onMounted, ref, watch, watchEffect} from "vue";
import {ArrowLeft, ChevronLeft, ChevronRight} from "@lucide/vue";
import {useSharingStore} from "@stores/sharing.ts";
import type {
  SharingClosureOut,
  SharingClosureWrite,
  SharingGroupOut,
  SharingPeriodOut, SharingSuggestedTransferOut, SharingTransferOut, SharingTransferWrite,
} from "@api/sharing.ts";
import type {SharingMemberOut} from "@api/sharing.ts";
import {useRouter} from "vue-router";
import {getLocale} from "@utils/locale.ts";
import {formatMoney} from "@utils/format.ts";
import SharingGroupLinkTransactionModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupLinkTransactionModal.vue";
import SharingGroupPeriodCard
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupPeriodCard.vue";
import SharingGroupDeletePeriodModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupDeletePeriodModal.vue";
import SharingGroupIncomeAllocations
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupIncomeAllocations.vue";
import SharingGroupExpenses
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupExpenses.vue";
import SharingGroupIncomeAllocationsModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupIncomeAllocationsModal.vue";
import SharingGroupTerms
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupTerms.vue";
import SharingGroupCreateClosureModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupCreateClosureModal.vue";
import SharingGroupClosureSection
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupClosureSection.vue";
import SlidingTabs, {type SlidingTabItem} from "@components/inputs/SlidingTabs.vue";
import SharingGroupDeclareTransferModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupDeclareTransferModal.vue";
import SharingGroupAcceptTransferModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupAcceptTransferModal.vue";
import SharingGroupConfirmClosureModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupConfirmClosureModal.vue";

const props = defineProps<{ id: string }>();

const sharingStore = useSharingStore();

const router = useRouter();

onMounted(async () => {
  if (!sharingStore.sharingGroups.some(g => g.public_id === props.id))
    await sharingStore.fetchSharingGroups()
  await sharingStore.fetchClosures(props.id)
})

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
    default:
      return "bg-white/5 text-zinc-400 border-white/10";
  }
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
  await sharingStore.fetchClosures(group.value.public_id)
}

const handleUnlinkTransactions = async (publicIds: string[]) => {
  if (!group.value) return;
  await sharingStore.unlinkTransactions(group.value.public_id, publicIds)
  await sharingStore.fetchSharingGroups();
  await sharingStore.fetchTransactionsFromPeriod(group.value.public_id, selectedPeriod.value!, 15, true)
  await sharingStore.fetchClosures(group.value.public_id)
}

const isLinkAllocationModalOpen = ref(false);

const onLinkAllocations = () => {
  isLinkAllocationModalOpen.value = true;
}

// The allocation moves the incomes of its period, hence the balances of the group.
const refreshAllocations = async () => {
  if (!group.value) return;
  await sharingStore.fetchSharingGroups();
  if (selectedPeriod.value) {
    await sharingStore.listIncomeAllocations(group.value.public_id, selectedPeriod.value, 15, true)
  }
}

const handleSaveAllocation = async (transactionPublicId: string, amount: string) => {
  if (!group.value) return;
  await sharingStore.updateIncomeAllocation(group.value.public_id, transactionPublicId, {amount})
  await refreshAllocations()
  await sharingStore.fetchClosures(group.value.public_id)
}

const handleRemoveAllocation = async (transactionPublicId: string) => {
  if (!group.value) return;
  await sharingStore.removeIncomeAllocation(group.value.public_id, transactionPublicId)
  await refreshAllocations()
  await sharingStore.fetchClosures(group.value.public_id)
}


const handleCreateClosureOpenModal = () => {
  isCreateClosureModalOpen.value = true
}

const isCreateClosureModalOpen = ref(false)
const isCreatingClosure = ref(false)

const onCreateClosure = async (payload: SharingClosureWrite) => {
  if (!group.value || isCreatingClosure.value) return

  isCreatingClosure.value = true

  try {
    await sharingStore.createClosure(group.value.public_id, payload)
    await sharingStore.fetchSharingGroups()
    await sharingStore.fetchClosures(group.value.public_id)

    if (selectedPeriod.value)
      await sharingStore.fetchTransactionsFromPeriod(group.value.public_id, selectedPeriod.value, 15, true)

    isCreateClosureModalOpen.value = false
  } finally {
    isCreatingClosure.value = false
  }
}

const isResumingClosure = ref(false)

const handleResumeClosure = async (closureId: string) => {
  if (!group.value || isResumingClosure.value) return
  isResumingClosure.value = true
  try {
    await sharingStore.resumeClosure(group.value.public_id, closureId)
    await sharingStore.fetchClosures(group.value.public_id)
  } finally {
    isResumingClosure.value = false
  }
}

const isCancelingClosure = ref(false)

const handleCancelClosure = async (closureId: string) => {
  if (!group.value || isCancelingClosure.value) return
  isCancelingClosure.value = true
  try {
    await sharingStore.cancelClosure(group.value.public_id, closureId)
    await sharingStore.fetchClosures(group.value.public_id)
  } finally {
    isCancelingClosure.value = false
  }
}

const isOpenTransferCreateModalOpen = ref(false)
const currentTransferCreate = ref<SharingSuggestedTransferOut | null>(null)
const isCreatingTransfer = ref(false)

const onOpenTransferCreateModal = (transfer: SharingSuggestedTransferOut) => {
  isOpenTransferCreateModalOpen.value = true
  currentTransferCreate.value = transfer
}

const handleTransferCreate = async (payload: SharingTransferWrite) => {
  if (!selectedPeriod.value || !group.value) return
  isCreatingTransfer.value = true
  try {
    await sharingStore.declareTransfer(
        group.value.public_id,
        sharingStore.closures[selectedPeriod.value.public_id].public_id,
        payload
    )
    await sharingStore.fetchClosures(group.value.public_id)

    isOpenTransferCreateModalOpen.value = false
  } finally {
    isCreatingTransfer.value = false
  }
}

const isOpenTransferAcceptModalOpen = ref(false)
const currentTransferAccept = ref<SharingTransferOut | null>(null)
const isAcceptingTransfer = ref(false)

const onOpenAcceptTransferModal = (transfer: SharingTransferOut) => {
  isOpenTransferAcceptModalOpen.value = true
  currentTransferAccept.value = transfer
}

const handleAcceptTransfer = async (accountId: string) => {
  if (!selectedPeriod.value || !group.value || !currentTransferAccept.value) return

  isAcceptingTransfer.value = true
  try {
    await sharingStore.acceptTransfer(
        group.value.public_id,
        sharingStore.closures[selectedPeriod.value.public_id].public_id,
        currentTransferAccept.value.public_id,
        {to_account_public_id: accountId}
    )
    await sharingStore.fetchClosures(group.value.public_id)
    await sharingStore.fetchSharingGroups()

    isOpenTransferAcceptModalOpen.value = false
  } finally {
    isAcceptingTransfer.value = false
  }
}

const handleWithdrawTransfer = async (transferId: string) => {
  if (!selectedPeriod.value || !group.value) return
  await sharingStore.withdrawTransfer(
      group.value.public_id,
      sharingStore.closures[selectedPeriod.value.public_id].public_id,
      transferId
  )
  await sharingStore.fetchClosures(group.value.public_id)
  isOpenTransferCreateModalOpen.value = false
}

const isConfirmClosureModalOpen = ref(false)
const isConfirmingClosure = ref(false)
const currentClosure = ref<SharingClosureOut | null>(null)

const onOpenConfirmClosureModal = () => {
  if (!selectedPeriod.value || !group.value) return
  currentClosure.value = sharingStore.closures[selectedPeriod.value.public_id]
  isConfirmClosureModalOpen.value = true
}

const handleConfirmClosure = async () => {
  if (!group.value || !currentClosure.value) return
  try {
    isConfirmingClosure.value = true
    await sharingStore.confirmClosure(group.value.public_id, currentClosure.value.public_id)
    await sharingStore.fetchSharingGroups()
    await sharingStore.fetchClosures(group.value.public_id)
    currentClosure.value = null
  } finally {
    isConfirmingClosure.value = false
  }
}

type SharingContentTab = 'incomes' | 'expenses'

const activeContentTab = ref<SharingContentTab>('expenses')

const contentTabs: SlidingTabItem<SharingContentTab>[] = [
  {id: 'incomes', label: 'Incomes'},
  {id: 'expenses', label: 'Expenses'}
]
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
            Periods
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

      <SharingGroupClosureSection :group="group"
                                  :periods="periods"
                                  :selected-period="selectedPeriod"
                                  :get-member="getMember"
                                  :get-member-name="getMemberName"
                                  :get-initials="getInitials"
                                  @create="handleCreateClosureOpenModal"
                                  @resume="handleResumeClosure"
                                  @cancel="handleCancelClosure"
                                  @withdrawTransfer="handleWithdrawTransfer"
                                  @openTransferModal="onOpenTransferCreateModal"
                                  @openTransferAcceptModal="onOpenAcceptTransferModal"
                                  @openConfirmClosureModal="onOpenConfirmClosureModal"/>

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

        <!-- Rules: current, upcoming and pending, with the votes -->
        <SharingGroupTerms :group="group"
                           :selected-period-id="selectedPeriodId"
                           :get-member="getMember"
                           :get-member-name="getMemberName"
                           :get-initials="getInitials"/>

        <!-- Mobile tabs -->
        <div class="flex justify-center lg:hidden">
          <SlidingTabs
              v-model="activeContentTab"
              :items="contentTabs"
          />
        </div>
        <div class="flex min-h-0 flex-1 flex-col gap-4 lg:grid lg:grid-cols-2 lg:gap-6">

          <!-- Incomes allocated to the period -->
          <SharingGroupIncomeAllocations
              :group="group"
              :period="selectedPeriod"
              :get-member="getMember"
              :get-member-name="getMemberName"
              :get-initials="getInitials"
              @link="onLinkAllocations"
              :class="{ 'hidden lg:flex': activeContentTab !== 'incomes' }"
          />

          <!-- Expenses -->
          <SharingGroupExpenses
              :group="group"
              :period="selectedPeriod"
              :get-member="getMember"
              :get-member-name="getMemberName"
              :get-initials="getInitials"
              @link="onLinkTransactions"
              :class="{ 'hidden lg:flex': activeContentTab !== 'expenses' }"
          />
        </div>
      </template>
    </template>

    <p v-else class="py-10 text-center text-sm text-zinc-500 dark:text-zinc-400">
      Loading group...
    </p>
    <!-- Modals -->
    <SharingGroupIncomeAllocationsModal v-model="isLinkAllocationModalOpen"
                                        :group="group"
                                        @save="handleSaveAllocation"
                                        @remove="handleRemoveAllocation"/>
    <SharingGroupLinkTransactionModal v-model="isLinkTransactionsModalOpen"
                                      :group="group"
                                      @link="handleLinkTransactions"
                                      @unlink="handleUnlinkTransactions"/>
    <SharingGroupDeletePeriodModal v-if="selectedPeriodToDelete"
                                   :format-period="formatPeriod"
                                   v-model="isDeletePeriodModalOpen"
                                   :period="selectedPeriodToDelete"
                                   @delete="onDeletePeriod"/>
    <SharingGroupCreateClosureModal v-if="isCreateClosureModalOpen && group"
                                    v-model="isCreateClosureModalOpen"
                                    :submitting="isCreatingClosure"
                                    :group="group"
                                    :periods="periods"
                                    :format-period="formatPeriod"
                                    @create="onCreateClosure"/>
    <SharingGroupDeclareTransferModal v-if="isOpenTransferCreateModalOpen && group"
                                      v-model="isOpenTransferCreateModalOpen"
                                      :submitting="isCreatingTransfer"
                                      :group="group"
                                      :currentTransfer="currentTransferCreate"
                                      @create="handleTransferCreate"/>
    <SharingGroupAcceptTransferModal v-if="isOpenTransferAcceptModalOpen"
                                     v-model="isOpenTransferAcceptModalOpen"
                                     :submitting="isAcceptingTransfer"
                                     :get-member="getMember"
                                     :get-member-name="getMemberName"
                                     :get-initials="getInitials"
                                     :transfer="currentTransferAccept"
                                     @accept="handleAcceptTransfer"/>
    <SharingGroupConfirmClosureModal v-if="isConfirmClosureModalOpen && currentClosure && group"
                                     v-model="isConfirmClosureModalOpen"
                                     :submitting="isConfirmingClosure"
                                     :group="group"
                                     :closure="currentClosure"
                                     :get-member="getMember"
                                     :get-member-name="getMemberName"
                                     :get-initials="getInitials"
                                     @confirm="handleConfirmClosure"/>
  </div>
</template>
