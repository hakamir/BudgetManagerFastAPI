```vue
<script setup lang="ts">
import {computed, onMounted, ref} from "vue";
import {useSharingStore} from "@stores/sharing.ts";
import type {
  SharingBalanceOut,
  SharingGroupOut, SharingGroupWrite,
  SharingMemberOut,
  SharingTermsOut,
} from "@api/sharing.ts";
import SharingGroupCreateModal from "@views/dashboard/shared/components/SharingGroupCreateModal.vue";
import SharingGroupOptionMenu from "@views/dashboard/shared/components/SharingGroupOptionMenu.vue";
import SharingGroupConfirmDeletionModal from "@views/dashboard/shared/components/SharingGroupConfirmDeletionModal.vue";

const sharingStore = useSharingStore();

onMounted(async () => {
  await sharingStore.fetchSharingGroups();
});

const sharingGroups = computed(() => sharingStore.sharingGroups);

const getMember = (group: SharingGroupOut, userPublicId: string) =>
    group.members.find((member) => member.user_public_id === userPublicId);

const getMemberName = (member: SharingMemberOut | undefined) => {
  if (!member) return "Unknown user";

  const name = [member.first_name, member.last_name].filter(Boolean).join(" ");

  return name || "Unknown user";
};

const getInitials = (member: SharingMemberOut) => {
  const initials = `${member.first_name?.charAt(0) ?? ""}${member.last_name?.charAt(0) ?? ""}`;

  return initials.toUpperCase() || "?";
};

const formatAmount = (amount: string, currency: string) =>
    new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
    }).format(Number(amount));

const formatDate = (date: string) =>
    new Intl.DateTimeFormat(undefined, {
      day: "numeric",
      month: "short",
      year: "numeric",
    }).format(new Date(date));

const formatPeriod = (terms: SharingTermsOut) => {
  const unit = terms.period_unit.replace("day", "day").replace("week", "week").replace("month", "month");
  return `${terms.period_count} ${unit}${terms.period_count > 1 ? "s" : ""}`;
};

const splitModeLabel = (mode: SharingTermsOut["split_mode"]) => {
  switch (mode) {
    case "equal":
      return "Equal";
    case "income_prorata":
      return "Income prorata";
    case "manual":
      return "Manual";
  }
};

const getBalanceLabel = (balance: SharingBalanceOut) => {
  const amount = Number(balance.net_amount);

  if (amount > 0) return "is owed";
  if (amount < 0) return "owes";
  return "settled";
};

const getBalanceClass = (balance: SharingBalanceOut) => {
  const amount = Number(balance.net_amount);

  if (amount > 0) return "text-emerald-600 dark:text-emerald-400";
  if (amount < 0) return "text-rose-600 dark:text-rose-400";
  return "text-zinc-500 dark:text-zinc-400";
};

const getVotesSummary = (terms: SharingTermsOut) => {
  const approved = terms.votes.filter((vote) => vote.approved).length;
  const rejected = terms.votes.filter((vote) => !vote.approved).length;

  return {approved, rejected, total: terms.votes.length};
};

const isSharingGroupModalOpen = ref(false)
const isDeleteSharingGroupOpenModal = ref(false)
let selectedGroupForDeletion = ref<SharingGroupOut | null>(null)

const handleAddNewGroup = (payload: SharingGroupWrite) => {
  sharingStore.createSharingGroups(payload)
}

const handleDelete = (group: SharingGroupOut) => {
  selectedGroupForDeletion.value = group
  isDeleteSharingGroupOpenModal.value = true
}

const confirmDelete = (groupId: string) => {
  sharingStore.deleteSharingGroup(groupId)
}

</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Header -->
    <div class="flex items-center justify-between">
      <div>
        <h1 class="font-display text-2xl font-semibold text-zinc-900 dark:text-white">
          Shared budgets
        </h1>
        <p class="mt-1 text-sm text-zinc-500 dark:text-zinc-400">
          Manage shared budgets with other users
        </p>
      </div>

      <button @click="isSharingGroupModalOpen = true"
              class="rounded-full bg-royalblue-500 px-4 py-2 text-sm font-medium text-white
               transition-colors duration-200 hover:bg-royalblue-600"
      >
        + Add New group
      </button>
    </div>
    <section v-for="group in sharingGroups"
             :key="group.public_id"
             class="overflow-hidden rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <!-- Header -->
      <header
          class="flex flex-col gap-3 border-b border-zinc-200 px-4 py-3 sm:flex-row sm:items-center sm:justify-between dark:border-zinc-800">
        <div class="flex min-w-0 items-center gap-3">
          <div
              class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-zinc-200 text-sm font-semibold text-zinc-600 dark:border-zinc-700 dark:text-zinc-300">
            {{ group.name.charAt(0).toUpperCase() }}
          </div>

          <div class="min-w-0">
            <h2 class="truncate text-sm font-semibold text-zinc-900 dark:text-zinc-100">
              {{ group.name }}
            </h2>

            <div class="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-zinc-500 dark:text-zinc-400">
              <span>{{ group.currency }}</span>
              <span class="text-zinc-300 dark:text-zinc-700">·</span>
              <span>{{ group.members.length }} members</span>
              <span v-if="group.created_at" class="hidden sm:inline text-zinc-300 dark:text-zinc-700">·</span>
              <span v-if="group.created_at" class="hidden sm:inline">Created {{ formatDate(group.created_at) }}</span>
            </div>
          </div>
        </div>

        <div class="flex items-center gap-2">
          <span v-if="group.pending_terms"
                class="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700 dark:bg-amber-950/40 dark:text-amber-400">
            Terms pending
          </span>

          <span v-if="group.archived_at"
                class="rounded-full bg-zinc-100 px-2 py-0.5 text-[11px] font-medium text-zinc-500 dark:bg-zinc-800 dark:text-zinc-400">
            Archived
          </span>

          <span v-else
                class="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400">
            Active
          </span>
          <SharingGroupOptionMenu v-if="sharingStore.isOwner(group)" :group="group" @delete="handleDelete"/>
        </div>

      </header>

      <!-- Members -->
      <div class="flex items-center gap-3 border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
        <div class="flex -space-x-2">
          <div v-for="member in group.members"
               :key="member.user_public_id"
               :title="getMemberName(member)"
               class="flex h-8 w-8 items-center justify-center overflow-hidden rounded-full border-2 border-white bg-zinc-100 text-[10px] font-semibold text-zinc-500 dark:border-zinc-900 dark:bg-zinc-800 dark:text-zinc-400">
            <img v-if="member.avatar_url"
                 :src="member.avatar_url"
                 :alt="getMemberName(member)"
                 class="h-full w-full object-cover">

            <span v-else>{{ getInitials(member) }}</span>
          </div>
        </div>

        <div class="min-w-0 text-xs">
          <span class="text-zinc-500 dark:text-zinc-400">Members</span>
          <span class="ml-1 font-medium text-zinc-700 dark:text-zinc-300">
            {{ group.members.filter((member) => member.status === "active").length }} active
          </span>
          <span v-if="group.members.some((member) => member.status === 'invited')"
                class="ml-2 text-amber-600 dark:text-amber-400">
            · {{ group.members.filter((member) => member.status === "invited").length }} invited
          </span>
        </div>
      </div>

      <!-- Main content -->
      <div class="grid lg:grid-cols-[1.2fr_1fr]">
        <!-- Current period -->
        <div class="border-b border-zinc-200 p-4 lg:border-r lg:border-b-0 dark:border-zinc-800">
          <div class="mb-3 flex items-center justify-between">
            <div>
              <p class="text-xs font-medium uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
                Current period
              </p>

              <p v-if="group.current_period"
                 class="mt-0.5 text-xs text-zinc-400 dark:text-zinc-500">
                {{ formatDate(group.current_period.starts_on) }}
                <span class="mx-1">→</span>
                {{ formatDate(group.current_period.ends_on) }}
              </p>
            </div>

            <span v-if="group.current_period"
                  class="rounded-full px-2 py-0.5 text-[11px] font-medium"
                  :class="{
                    'bg-blue-50 text-blue-700 dark:bg-blue-950/40 dark:text-blue-400': group.current_period.status === 'open',
                    'bg-amber-50 text-amber-700 dark:bg-amber-950/40 dark:text-amber-400': group.current_period.status === 'closed',
                    'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400': group.current_period.status === 'settled',
                  }">
              {{ group.current_period.status }}
            </span>
          </div>

          <template v-if="group.current_period">
            <div class="divide-y divide-zinc-100 dark:divide-zinc-800">
              <div v-for="balance in group.current_period.balances"
                   :key="balance.user_public_id"
                   class="flex items-center justify-between gap-3 py-2 first:pt-0 last:pb-0">
                <div class="flex min-w-0 items-center gap-2">
                  <div
                      class="flex h-7 w-7 shrink-0 items-center justify-center overflow-hidden rounded-full bg-zinc-100 text-[9px] font-semibold text-zinc-500 dark:bg-zinc-800 dark:text-zinc-400">
                    <img v-if="getMember(group, balance.user_public_id)?.avatar_url"
                         :src="getMember(group, balance.user_public_id)!.avatar_url!"
                         :alt="getMemberName(getMember(group, balance.user_public_id))"
                         class="h-full w-full object-cover">

                    <span v-else>
                      {{ getInitials(getMember(group, balance.user_public_id)!) }}
                    </span>
                  </div>

                  <div class="min-w-0">
                    <p class="truncate text-xs font-medium text-zinc-700 dark:text-zinc-300">
                      {{ getMemberName(getMember(group, balance.user_public_id)) }}
                      <span v-if="getMember(group, balance.user_public_id)?.is_me"
                            class="ml-1 text-zinc-400 dark:text-zinc-500">
                        (you)
                      </span>
                    </p>

                    <p class="text-[11px] text-zinc-400 dark:text-zinc-500">
                      Paid {{ formatAmount(balance.paid_amount, group.currency) }}
                      · Due {{ formatAmount(balance.due_amount, group.currency) }}
                    </p>
                  </div>
                </div>

                <div class="shrink-0 text-right">
                  <p class="text-xs font-semibold" :class="getBalanceClass(balance)">
                    {{ formatAmount(balance.net_amount, group.currency) }}
                  </p>

                  <p class="text-[10px] text-zinc-400 dark:text-zinc-500">
                    {{ getBalanceLabel(balance) }}
                  </p>
                </div>
              </div>
            </div>
          </template>

          <p v-else class="text-sm text-zinc-500 dark:text-zinc-400">
            No current period.
          </p>
        </div>

        <!-- Terms -->
        <div class="p-4">
          <div class="mb-3 flex items-center justify-between">
            <div>
              <p class="text-xs font-medium uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
                Current terms
              </p>

              <p v-if="group.current_terms"
                 class="mt-0.5 text-xs text-zinc-400 dark:text-zinc-500">
                Effective {{ formatDate(group.current_terms.effective_from) }}
              </p>
            </div>

            <span v-if="group.current_terms"
                  class="text-xs font-medium text-zinc-700 dark:text-zinc-300">
              {{ splitModeLabel(group.current_terms.split_mode) }}
            </span>
          </div>

          <template v-if="group.current_terms">
            <div class="grid grid-cols-2 gap-2 sm:grid-cols-3">
              <div class="rounded-lg bg-zinc-50 p-2.5 dark:bg-zinc-800/60">
                <p class="text-[10px] uppercase tracking-wide text-zinc-400 dark:text-zinc-500">
                  Frequency
                </p>
                <p class="mt-1 text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  {{ formatPeriod(group.current_terms) }}
                </p>
              </div>

              <div class="rounded-lg bg-zinc-50 p-2.5 dark:bg-zinc-800/60">
                <p class="text-[10px] uppercase tracking-wide text-zinc-400 dark:text-zinc-500">
                  Shares
                </p>
                <p class="mt-1 text-xs font-medium text-zinc-700 dark:text-zinc-300">
                  {{ group.current_terms.shares.length }} members
                </p>
              </div>
            </div>

            <div class="mt-3 divide-y divide-zinc-100 dark:divide-zinc-800">
              <div v-for="share in group.current_terms.shares"
                   :key="share.user_public_id"
                   class="flex items-center justify-between py-2 first:pt-0 last:pb-0">
                <span class="truncate text-xs text-zinc-600 dark:text-zinc-400">
                  {{ getMemberName(getMember(group, share.user_public_id)) }}
                </span>

                <div class="ml-3 flex shrink-0 items-center gap-3 text-xs">
                  <span v-if="share.declared_income"
                        class="text-zinc-400 dark:text-zinc-500">
                    {{ formatAmount(share.declared_income, group.currency) }}
                  </span>

                  <span v-if="share.weight"
                        class="font-medium text-zinc-700 dark:text-zinc-300">
                    {{ Number(share.weight).toFixed(1) }}%
                  </span>
                </div>
              </div>
            </div>
          </template>

          <p v-else class="text-sm text-zinc-500 dark:text-zinc-400">
            No terms defined.
          </p>

          <!-- Pending terms -->
          <div v-if="group.pending_terms"
               class="mt-4 rounded-lg border border-amber-200 bg-amber-50/60 p-3 dark:border-amber-900/60 dark:bg-amber-950/20">
            <div class="flex items-center justify-between gap-3">
              <p class="text-xs font-medium text-amber-800 dark:text-amber-300">
                New terms proposed
              </p>

              <span class="text-[11px] text-amber-600 dark:text-amber-400">
                {{ getVotesSummary(group.pending_terms).approved }}/{{ group.pending_terms.votes.length }} approved
              </span>
            </div>

            <p class="mt-1 text-[11px] text-amber-700/80 dark:text-amber-400/80">
              {{ splitModeLabel(group.pending_terms.split_mode) }}
              · effective {{ formatDate(group.pending_terms.effective_from) }}
            </p>
          </div>

          <!-- Upcoming terms -->
          <div v-if="group.upcoming_terms"
               class="mt-3 border-t border-zinc-200 pt-3 dark:border-zinc-800">
            <div class="flex items-center justify-between gap-3">
              <span class="text-[11px] font-medium uppercase tracking-wide text-zinc-400 dark:text-zinc-500">
                Upcoming terms
              </span>

              <span class="text-xs font-medium text-zinc-600 dark:text-zinc-300">
                {{ splitModeLabel(group.upcoming_terms.split_mode) }}
              </span>
            </div>

            <p class="mt-1 text-[11px] text-zinc-400 dark:text-zinc-500">
              Effective {{ formatDate(group.upcoming_terms.effective_from) }}
              · {{ formatPeriod(group.upcoming_terms) }}
            </p>
          </div>
        </div>
      </div>

      <!-- Footer -->
      <footer
          class="flex flex-col gap-2 border-t border-zinc-200 px-4 py-2.5 text-[11px] text-zinc-400 sm:flex-row sm:items-center sm:justify-between dark:border-zinc-800 dark:text-zinc-500">
        <span>
          Updated {{ formatDate(group.updated_at) }}
        </span>

        <div class="flex items-center gap-3">
          <span v-if="group.current_period?.closed_at">
            Closed {{ formatDate(group.current_period.closed_at) }}
          </span>

          <span v-if="group.current_period?.settled_at">
            Settled {{ formatDate(group.current_period.settled_at) }}
          </span>
        </div>
      </footer>
    </section>
    <SharingGroupCreateModal v-model="isSharingGroupModalOpen"
                             @submit="handleAddNewGroup"/>
    <SharingGroupConfirmDeletionModal v-if="selectedGroupForDeletion"
                                      v-model="isDeleteSharingGroupOpenModal"
                                      :group="selectedGroupForDeletion"
                                      @delete="confirmDelete"/>
  </div>
</template>

<style scoped></style>
```
