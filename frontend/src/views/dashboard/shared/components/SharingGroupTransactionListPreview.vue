<script setup lang="ts">
import type {TransactionOut} from "@api/transaction.ts";

const props = defineProps<{
  transactions: TransactionOut[];
}>();

const formatAmount = (amount: number, currency: string) =>
    new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
    }).format(Number(amount));

const formatDate = (date: Date) =>
    new Intl.DateTimeFormat(undefined, {
      day: "numeric",
      month: "short",
    }).format(new Date(date));

const getAmountClass = (transaction: TransactionOut) =>
    Number(transaction.amount) < 0
        ? "text-zinc-700 dark:text-zinc-300"
        : "text-emerald-600 dark:text-emerald-400";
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

      <span v-if="transactions.length"
            class="text-[11px] text-zinc-400 dark:text-zinc-500">
        Latest
      </span>
    </div>

    <div v-if="transactions.length"
         class="divide-y divide-zinc-100 dark:divide-zinc-800">
      <div v-for="transaction in transactions"
           :key="transaction.public_id"
           class="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0">
        <div class="min-w-0">
          <p class="truncate text-xs font-medium text-zinc-700 dark:text-zinc-300">
            {{ transaction.label }}
          </p>

          <p class="mt-0.5 text-[11px] text-zinc-400 dark:text-zinc-500">
            {{ formatDate(transaction.booked_on) }}
          </p>
        </div>

        <p class="shrink-0 text-xs font-semibold"
           :class="getAmountClass(transaction)">
          {{ formatAmount(transaction.amount, transaction.currency) }}
        </p>
      </div>
    </div>

    <div v-else
         class="flex min-h-32 items-center justify-center rounded-lg border border-dashed
                border-zinc-200 dark:border-zinc-800">
      <p class="text-xs text-zinc-400 dark:text-zinc-500">
        No transactions for this period.
      </p>
    </div>
  </div>
</template>

<style scoped>
</style>