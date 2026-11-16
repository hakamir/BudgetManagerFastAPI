<script setup lang="ts">
import BaseModal from "@components/modal/BaseModal.vue";
import type {
  SharingGroupOut,
  SharingMemberOut,
  SharingSuggestedTransferOut,
  SharingTransferWrite
} from "@api/sharing.ts";
import AppSelect from "@components/inputs/AppSelect.vue";
import DayCalendar from "@components/calendar/DayCalendar.vue";
import {computed, ref} from "vue";
import {useAccountStore} from "@stores/account.ts";
import MoneyInput from "@components/inputs/MoneyInput.vue";

const accountStore = useAccountStore()

const props = defineProps<{
  group: SharingGroupOut
  submitting: boolean
  currentTransfer: SharingSuggestedTransferOut | null
  modelValue: boolean
}>()

const transfer = ref<SharingTransferWrite>({
  to_user_public_id: props.currentTransfer?.to_user_public_id ?? "",
  from_account_public_id: "",
  amount: Number(props.currentTransfer?.amount) ?? 0,
  transferred_on: new Date().toISOString().split("T")[0]
})

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'create': [payload: SharingTransferWrite]
}>()

const close = () => {
  emit('update:modelValue', false)
}

const onCreate = () => {
  emit('create', transfer.value)
}

const getMemberName = (member: SharingMemberOut) => {
  const name = [member.first_name, member.last_name].filter(Boolean).join(" ")
  return name || "Unknown user"
}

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

const updateTransferDate = (transfer: SharingTransferWrite, value: string | null) => {
  transfer.transferred_on = value ?? ""
}

const hasValidTransfers = computed(() =>
    transfer.value.to_user_public_id !== "" &&
    transfer.value.from_account_public_id !== "" &&
    Number.isFinite(Number(transfer.value.amount)) &&
    Number(transfer.value.amount) > 0 &&
    transfer.value.transferred_on !== "",
)

const canCreate = computed(() =>
    hasValidTransfers.value &&
    !props.submitting,
)
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      title="Declare transfer"
      max-width="max-w-2xl"
  >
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
        <MoneyInput
            v-model.number="transfer.amount"
            :min="0"
            width="100%"
            currency="EUR"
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
            width="100%"
        />
      </div>
    </div>
    <template #footer>
      <div class="flex items-center justify-end gap-3">
        <div class="flex items-center gap-2">
          <button type="button"
                  @click="close"
                  class="rounded-full px-4 py-2 text-sm text-zinc-500 transition hover:bg-zinc-100 disabled:opacity-40 dark:hover:bg-white/5"
          >
            Cancel
          </button>
          <button type="button"
                  @click="onCreate"
                  :disabled="!canCreate"
                  class="rounded-full bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-30 dark:bg-white dark:text-zinc-900"
          >
            Create
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>

<style scoped>

</style>