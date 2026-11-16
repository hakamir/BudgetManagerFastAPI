<script setup lang="ts">
import type {TransactionOut} from "@api/transaction.ts";
import type {SharingMemberOut} from "@api/sharing.ts";

const props = defineProps<{
  transactions: TransactionOut[];
  members: SharingMemberOut[];
}>();

const formatAmount = (amount: number | string, currency: string) =>
    new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
    }).format(Number(amount));

const formatDate = (date: Date | string) =>
    new Intl.DateTimeFormat(undefined, {
      day: "numeric",
      month: "short",
    }).format(new Date(date));

const getMember = (userPublicId: string | null) => {
  if (!userPublicId) return undefined;

  return props.members.find((member) => member.user_public_id === userPublicId);
};

const getMemberName = (member: SharingMemberOut | undefined) => {
  if (!member) return "Unknown user";

  const name = [member.first_name, member.last_name].filter(Boolean).join(" ");
  return name || "Unknown user";
};

const getInitials = (member: SharingMemberOut | undefined) => {
  if (!member) return "?";
  const initials = `${member.first_name?.charAt(0) ?? ""}${member.last_name?.charAt(0) ?? ""}`;
  return initials.toUpperCase() || "?";
};

const getAmountClass = (transaction: TransactionOut) =>
    transaction.kind === "income"
        ? "text-emerald-600 dark:text-emerald-400"
        : "text-zinc-700 dark:text-zinc-300";
</script>

<template>
  <div>
    <div class="mb-3 flex items-center justify-between">
      <div>
        <p class="text-xs font-medium uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
          Recent transactions
        </p>

        <p class="mt-0.5 text-xs text-zinc-400 dark:text-zinc-500">
          {{ transactions.length }} recent transaction{{ transactions.length > 1 ? "s" : "" }}
        </p>
      </div>
    </div>

    <div v-if="transactions.length"
         class="divide-y divide-zinc-100 dark:divide-zinc-800">
      <div v-for="transaction in transactions"
           :key="transaction.public_id"
           class="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0">

        <div class="flex min-w-0 items-center gap-2">
          <!-- Paid by -->
          <div class="flex h-7 w-7 shrink-0 items-center justify-center overflow-hidden rounded-full
                     bg-zinc-100 text-[9px] font-semibold text-zinc-500
                     dark:bg-zinc-800 dark:text-zinc-400"
               :title="getMemberName(getMember(transaction.paid_by_user_public_id))">
            <img v-if="getMember(transaction.paid_by_user_public_id)?.avatar_url"
                 :src="getMember(transaction.paid_by_user_public_id)!.avatar_url!"
                 :alt="getMemberName(getMember(transaction.paid_by_user_public_id))"
                 class="h-full w-full object-cover">

            <span v-else>
              {{ getInitials(getMember(transaction.paid_by_user_public_id)) }}
            </span>
          </div>

          <!-- Transaction information -->
          <div class="min-w-0">
            <p class="truncate text-xs font-medium text-zinc-700 dark:text-zinc-300">
              {{ transaction.label }}
            </p>

            <p class="mt-0.5 truncate text-[11px] text-zinc-400 dark:text-zinc-500">
              {{ getMemberName(getMember(transaction.paid_by_user_public_id)) }}
              <span class="mx-0.5">·</span>
              {{ formatDate(transaction.booked_on) }}
            </p>
          </div>
        </div>

        <!-- Amount -->
        <p class="shrink-0 text-xs font-semibold" :class="getAmountClass(transaction)">
          {{ formatAmount(transaction.amount, transaction.currency) }}
        </p>
      </div>
    </div>

    <div v-else
         class="flex min-h-12 md:min-h-32 items-center justify-center rounded-lg border border-dashed
                border-zinc-200 dark:border-zinc-800">
      <p class="text-xs text-zinc-400 dark:text-zinc-500">
        No transactions for the current period.
      </p>
    </div>
  </div>
</template>

<style scoped>
</style>