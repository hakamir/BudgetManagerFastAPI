<script setup lang="ts">
import BaseModal from "@components/modal/BaseModal.vue";
import DayCalendar from "@components/calendar/DayCalendar.vue";
import AppSelect from "@components/inputs/AppSelect.vue";
import {useAccountStore} from "@stores/account.ts";
import type {
  SharingClosureWrite,
  SharingGroupOut,
  SharingPeriodOut,
  SharingRemainderPolicy,
  SharingTransferWrite,
} from "@api/sharing.ts";
import type {SharingMemberOut} from "@api/sharing.ts";
import {computed, ref, watch} from "vue";

const props = defineProps<{
  modelValue: boolean
  submitting: boolean
  group: SharingGroupOut
  periods: SharingPeriodOut[]
  formatPeriod: (period: SharingPeriodOut) => string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'create': [payload: SharingClosureWrite]
}>()

const accountStore = useAccountStore()

const remainderPolicy = ref<SharingRemainderPolicy>("carry")
const selectedPeriodIds = ref<string[]>([])
const transfers = ref<SharingTransferWrite[]>([])

const today = () => {
  const date = new Date()
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, "0")
  const day = String(date.getDate()).padStart(2, "0")
  return `${year}-${month}-${day}`
}

const eligiblePeriods = computed(() => {
  const openPeriods = props.periods
      .filter(period => period.status === "open")
      .sort((a, b) => a.starts_on.localeCompare(b.starts_on))

  const result: SharingPeriodOut[] = []

  for (const period of openPeriods) {
    if (period.ends_on >= today()) break
    result.push(period)
  }

  return result
})

const activeMembers = computed(() => props.group.members.filter(
    member => member.status === "active" && !member.is_me,
))

const memberOptions = computed(() => activeMembers.value.map(member => ({
  value: member.user_public_id,
  label: getMemberName(member),
})))

const accountOptions = computed(() => accountStore.accounts.map(account => ({
  value: account.public_id,
  label: `${account.label} (${account.currency})`,
})))

const hasValidPeriods = computed(() => selectedPeriodIds.value.length > 0)

const hasValidTransfers = computed(() => transfers.value.every(transfer =>
    transfer.to_user_public_id !== "" &&
    transfer.from_account_public_id !== "" &&
    Number.isFinite(Number(transfer.amount)) &&
    Number(transfer.amount) > 0 &&
    transfer.transferred_on !== "",
))

const canCreate = computed(() =>
    hasValidPeriods.value &&
    hasValidTransfers.value &&
    !props.submitting,
)

const close = () => {
  if (props.submitting) return
  emit('update:modelValue', false)
}

const getMemberName = (member: SharingMemberOut) => {
  const name = [member.first_name, member.last_name].filter(Boolean).join(" ")
  return name || "Unknown user"
}

const selectPeriod = (period: SharingPeriodOut, checked: boolean) => {
  const index = eligiblePeriods.value.findIndex(item => item.public_id === period.public_id)
  if (index === -1) return

  selectedPeriodIds.value = checked
      ? eligiblePeriods.value.slice(0, index + 1).map(item => item.public_id)
      : eligiblePeriods.value.slice(0, index).map(item => item.public_id)
}

const isPeriodSelected = (period: SharingPeriodOut) =>
    selectedPeriodIds.value.includes(period.public_id)

const addTransfer = () => {
  transfers.value.push({
    to_user_public_id: "",
    from_account_public_id: "",
    amount: 0,
    transferred_on: today(),
  })
}

const removeTransfer = (index: number) => {
  transfers.value.splice(index, 1)
}

const updateTransferDate = (transfer: SharingTransferWrite, value: string | null) => {
  transfer.transferred_on = value ?? ""
}

const onCreate = () => {
  if (!canCreate.value) return

  const payload: SharingClosureWrite = {
    period_public_ids: [...selectedPeriodIds.value],
    remainder_policy: remainderPolicy.value,
    transfers: transfers.value.map((transfer): SharingTransferWrite => ({
      to_user_public_id: transfer.to_user_public_id,
      from_account_public_id: transfer.from_account_public_id,
      amount: Number(transfer.amount),
      transferred_on: transfer.transferred_on,
    })),
  }

  emit('create', payload)
}

watch(() => props.modelValue, async (opened) => {
  if (!opened) return

  selectedPeriodIds.value = eligiblePeriods.value.length
      ? [eligiblePeriods.value[0].public_id]
      : []
  remainderPolicy.value = "carry"
  transfers.value = []

  if (!accountStore.accounts.length)
    await accountStore.fetchUserAccounts()
}, {immediate: true})
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      title="Create closure"
      max-width="max-w-2xl"
  >
    <div class="flex flex-col gap-5">
      <div
          class="flex items-center gap-3 rounded-xl border border-blue-200 bg-blue-50 p-4 dark:border-blue-900/40 dark:bg-blue-900/10">
        <p class="text-sm text-blue-700 dark:text-blue-300">
          Create a closure for one or more consecutive periods. Other active members will need to confirm it.
        </p>
      </div>

      <section class="flex flex-col gap-3">
        <div>
          <h3 class="text-sm font-semibold text-zinc-900 dark:text-white">
            Periods to close
          </h3>
          <p class="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
            Select the last period to close. All previous open periods will be included.
          </p>
        </div>

        <div v-if="eligiblePeriods.length" class="flex flex-col gap-2">
          <label
              v-for="period in eligiblePeriods"
              :key="period.public_id"
              class="flex cursor-pointer items-center gap-3 rounded-xl border border-zinc-200 bg-white/70 px-4 py-3 transition hover:border-zinc-300 dark:border-white/10 dark:bg-zinc-900/50 dark:hover:border-white/20"
          >
            <input
                type="checkbox"
                :checked="isPeriodSelected(period)"
                @change="selectPeriod(period, ($event.target as HTMLInputElement).checked)"
                class="h-4 w-4 rounded border-zinc-300 text-orange-500 focus:ring-orange-500"
            />
            <span class="text-sm text-zinc-700 dark:text-zinc-200">
              {{ formatPeriod(period) }}
            </span>
            <span class="ml-auto text-xs text-zinc-400">
              {{ period.starts_on }} – {{ period.ends_on }}
            </span>
          </label>
        </div>

        <p v-else
           class="rounded-xl border border-zinc-200 p-4 text-sm text-zinc-500 dark:border-white/10 dark:text-zinc-400">
          There are no completed open periods available for closure.
        </p>
      </section>

      <section class="flex flex-col gap-3">
        <div>
          <h3 class="text-sm font-semibold text-zinc-900 dark:text-white">
            Remaining balance
          </h3>
          <p class="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
            Choose what happens to amounts that remain unpaid after declared transfers.
          </p>
        </div>

        <div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <label
              class="flex cursor-pointer items-start gap-3 rounded-xl border border-zinc-200 p-3 dark:border-white/10">
            <input
                v-model="remainderPolicy"
                type="radio"
                value="carry"
                class="mt-1 text-orange-500 focus:ring-orange-500"
            />
            <span>
              <span class="block text-sm font-medium text-zinc-800 dark:text-zinc-200">
                Carry forward
              </span>
              <span class="mt-1 block text-xs text-zinc-500 dark:text-zinc-400">
                Move the remaining balance to the next period.
              </span>
            </span>
          </label>

          <label
              class="flex cursor-pointer items-start gap-3 rounded-xl border border-zinc-200 p-3 dark:border-white/10">
            <input
                v-model="remainderPolicy"
                type="radio"
                value="waive"
                class="mt-1 text-orange-500 focus:ring-orange-500"
            />
            <span>
              <span class="block text-sm font-medium text-zinc-800 dark:text-zinc-200">
                Waive
              </span>
              <span class="mt-1 block text-xs text-zinc-500 dark:text-zinc-400">
                Forgive any remaining balance.
              </span>
            </span>
          </label>
        </div>
      </section>

      <section class="flex flex-col gap-3">
        <div class="flex items-center justify-between gap-3">
          <div>
            <h3 class="text-sm font-semibold text-zinc-900 dark:text-white">
              Transfers already made
            </h3>
            <p class="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
              Declare transfers you have already made outside the app.
            </p>
          </div>

          <button
              type="button"
              @click="addTransfer"
              :disabled="!activeMembers.length || !accountOptions.length"
              class="shrink-0 rounded-full border border-zinc-200 px-3 py-1.5 text-xs font-medium text-zinc-600 transition hover:bg-zinc-100 disabled:cursor-not-allowed disabled:opacity-40 dark:border-white/10 dark:text-zinc-300 dark:hover:bg-white/5"
          >
            Add transfer
          </button>
        </div>

        <p v-if="!activeMembers.length" class="text-xs text-zinc-500 dark:text-zinc-400">
          No other active member is available as a transfer recipient.
        </p>

        <p v-if="!accountOptions.length" class="text-xs text-zinc-500 dark:text-zinc-400">
          No account is available to declare a transfer.
        </p>

        <div
            v-for="(transfer, index) in transfers"
            :key="index"
            class="flex flex-col gap-3 rounded-xl border border-zinc-200 p-4 dark:border-white/10"
        >
          <div class="flex items-center justify-between">
            <h4 class="text-sm font-medium text-zinc-800 dark:text-zinc-200">
              Transfer {{ index + 1 }}
            </h4>
            <button
                type="button"
                @click="removeTransfer(index)"
                class="text-xs text-red-500 transition hover:text-red-600"
            >
              Remove
            </button>
          </div>

          <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <AppSelect
                v-model="transfer.to_user_public_id"
                label="Recipient"
                placeholder="Choose member"
                :options="memberOptions"
                searchable
            />

            <AppSelect
                v-model="transfer.from_account_public_id"
                label="Paid from"
                placeholder="Choose account"
                :options="accountOptions"
                searchable
            />

            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-zinc-700 dark:text-zinc-300">
                Amount
              </label>
              <input
                  v-model="transfer.amount"
                  type="number"
                  min="0.01"
                  step="0.01"
                  placeholder="0.00"
                  class="w-full rounded-full border border-zinc-300 bg-white px-4 py-2.5 text-sm text-zinc-900 outline-none transition focus:border-orange-400 focus:ring-2 focus:ring-orange-500/20 dark:border-white/10 dark:bg-zinc-950/50 dark:text-white"
              />
            </div>

            <div class="flex flex-col gap-1.5">
              <label class="text-sm font-medium text-zinc-700 dark:text-zinc-300">
                Transfer date
              </label>
              <DayCalendar
                  :booked-from="transfer.transferred_on || null"
                  :booked-to="transfer.transferred_on || null"
                  @update:booked-from="value => updateTransferDate(transfer, value)"
                  @update:booked-to="value => updateTransferDate(transfer, value)"
              />
            </div>
          </div>
        </div>

        <p v-if="!transfers.length" class="text-xs text-zinc-500 dark:text-zinc-400">
          You can create the closure without declaring a transfer.
        </p>
      </section>
    </div>

    <template #footer>
      <div class="flex items-center justify-between gap-3">
        <div class="text-xs text-zinc-500 dark:text-zinc-400">
          {{ selectedPeriodIds.length }} period(s) selected
        </div>
        <div class="flex items-center gap-2">
          <button
              type="button"
              @click="close"
              :disabled="submitting"
              class="rounded-full px-4 py-2 text-sm text-zinc-500 transition hover:bg-zinc-100 disabled:opacity-40 dark:hover:bg-white/5"
          >
            Cancel
          </button>
          <button type="button"
                  @click="onCreate"
                  :disabled="!canCreate"
                  class="rounded-full bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-30 dark:bg-white dark:text-zinc-900"
          >
            {{ submitting ? "Creating..." : "Create closure" }}
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>