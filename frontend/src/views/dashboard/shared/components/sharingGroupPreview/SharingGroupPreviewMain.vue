<script setup lang="ts">

import {formatDate, formatMoney} from "@utils/format.ts";
import {getLocale} from "@utils/locale.ts";
import SharingGroupTransactionListPreview
  from "@views/dashboard/shared/components/SharingGroupTransactionListPreview.vue";
import type {SharingBalanceOut, SharingGroupOut, SharingMemberOut} from "@api/sharing.ts";
import {useSharingStore} from "@stores/sharing.ts";
import {computed} from "vue";

const props = defineProps<{
  group: SharingGroupOut
  getMemberName: (member: SharingMemberOut | undefined) => string
  getInitials: (member: SharingMemberOut) => string
}>()

const sharingStore = useSharingStore()

const currentPeriod = computed(() => sharingStore.getCurrentPeriod(props.group))

const getMember = (group: SharingGroupOut, userPublicId: string) =>
    group.members.find((member) => member.user_public_id === userPublicId);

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

const isInvited = () => {
  return sharingStore.isInvited(props.group)
}

const acceptInvitation = () => {
  sharingStore.respondToInvitation(props.group.public_id, {response: "accept"})
}

const declineInvitation = () => {
  sharingStore.respondToInvitation(props.group.public_id, {response: "decline"})
}

</script>

<template>
  <div class="grid lg:grid-cols-[1.2fr_1fr]">
    <template v-if="isInvited()">
      <div class="flex items-center gap-2 p-4">
        <span class="text-sm text-zinc-600 dark:text-zinc-400">
          You've been invited to join this group.
        </span>
        <button @click.stop="acceptInvitation"
                class="rounded-full bg-royalblue-500 px-3 py-1.5 text-sm font-medium text-white
               transition-colors duration-200 hover:bg-royalblue-600"
        >
          Accept
        </button>
        <button @click.stop="declineInvitation"
                class="rounded-full bg-zinc-500 dark:bg-zinc-700 px-3 py-1.5 text-sm font-medium text-white
               transition-colors duration-200 hover:bg-zinc-600"
        >
          Decline
        </button>
      </div>
    </template>

    <template v-else>
      <!-- Recent transactions -->
      <div class="border-b border-zinc-200 p-4 lg:border-r lg:border-b-0 dark:border-zinc-800">
        <template v-if="currentPeriod">
          <SharingGroupTransactionListPreview
              :transactions="sharingStore.getPeriodTransactions(currentPeriod.public_id)"
              :members="group.members"
          />
        </template>
      </div>
      <!-- Current period -->
      <div class="p-4">
        <div class="mb-3 flex items-center justify-between">
          <div>
            <p class="text-xs font-medium uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
              Current period
            </p>

            <p v-if="currentPeriod"
               class="mt-0.5 text-xs text-zinc-400 dark:text-zinc-500">
              {{ formatDate(currentPeriod.starts_on) }}
              <span class="mx-1">→</span>
              {{ formatDate(currentPeriod.ends_on) }}
            </p>
          </div>

          <span v-if="currentPeriod"
                class="rounded-full px-2 py-0.5 text-[11px] font-medium"
                :class="{
                    'bg-blue-50 text-blue-700 dark:bg-blue-950/40 dark:text-blue-400': currentPeriod.status === 'open',
                    'bg-amber-50 text-amber-700 dark:bg-amber-950/40 dark:text-amber-400': currentPeriod.status === 'closed',
                  }">
              {{ currentPeriod.status }}
            </span>
        </div>

        <template v-if="currentPeriod">
          <div class="divide-y divide-zinc-100 dark:divide-zinc-800">
            <div v-for="balance in currentPeriod.balances"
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
                    Paid {{
                      formatMoney(Number(balance.paid_amount), $options = {
                        locale: getLocale(),
                        currency: group.currency
                      })
                    }}
                    · Due {{
                      formatMoney(Number(balance.due_amount), $options = {
                        locale: getLocale(),
                        currency: group.currency
                      })
                    }}
                  </p>
                </div>
              </div>

              <div class="shrink-0 text-right">
                <p class="text-xs font-semibold" :class="getBalanceClass(balance)">
                  {{
                    formatMoney(Number(balance.net_amount), $options = {
                      locale: getLocale(),
                      currency: group.currency
                    })
                  }}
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
    </template>
  </div>
</template>

<style scoped>

</style>