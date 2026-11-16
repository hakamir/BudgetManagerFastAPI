<script setup lang="ts">
import type {SharingMemberOut, SharingTransferOut} from "@api/sharing.ts";
import {ArrowRight, CircleQuestionMark} from "@lucide/vue";
import BaseModal from "@components/modal/BaseModal.vue";
import {formatDate, formatMoney} from "@utils/format.ts";
import MemberPill from "@views/dashboard/shared/components/sharingGroupDetails/components/MemberPill.vue";
import {computed, ref} from "vue";
import AppSelect from "@components/inputs/AppSelect.vue";
import {useAccountStore} from "@stores/account.ts";

const accountStore = useAccountStore()

const props = defineProps<{
  transfer: SharingTransferOut | null
  submitting: boolean
  getMember: (userPublicId: string | null) => SharingMemberOut | undefined
  getMemberName: (member: SharingMemberOut | undefined) => string
  getInitials: (member: SharingMemberOut) => string
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'accept': [accountId: string]
}>()

const close = () => {
  emit('update:modelValue', false)
}

const accountOptions = computed(() => accountStore.accounts.map(account => ({
  value: account.public_id,
  label: `${account.label} (${account.currency})`,
})))

const selectedAccountId = ref<string>('')

const onAccept = () => {
  if (!selectedAccountId.value || props.submitting) return
  emit('accept', selectedAccountId.value)
  close()
}

</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      title="Accept transfer"
      max-width="max-w-2xl"
  >
    <div v-if="transfer" class="flex flex-col gap-3">
      <div class="flex items-center gap-3 rounded-xl border border-blue-200 dark:border-blue-900/40
                    bg-blue-50 dark:bg-blue-900/10 p-4">
        <CircleQuestionMark class="text-blue-500 shrink-0 mt-0.5"/>
        <p class="text-sm text-blue-700 dark:text-blue-300">
          Your about to accept the following transfer.
        </p>
      </div>
      <div class="flex items-center justify-between">
        <span class="flex min-w-0 items-center gap-2">
          <MemberPill :member="getMember(transfer.from_user_public_id)"
                      :memberName="getMemberName(getMember(transfer.from_user_public_id))"
                      :avatarUrl="getMember(transfer.from_user_public_id)?.avatar_url"
                      :initials="getInitials(getMember(transfer.from_user_public_id)!)"
          />

          <ArrowRight class="shrink-0 text-zinc-400" :size="15"/>

          <MemberPill :member="getMember(transfer.to_user_public_id)"
                      :memberName="getMemberName(getMember(transfer.to_user_public_id))"
                      :avatarUrl="getMember(transfer.to_user_public_id)?.avatar_url"
                      :initials="getInitials(getMember(transfer.to_user_public_id)!)"
          />
        </span>

        <span class="flex justify-between text-xs text-zinc-400">
          {{ formatDate(transfer.transferred_on) }}
        </span>
        <span class="font-semibold tabular-nums">
          {{ formatMoney(Number(transfer.amount)) }}
        </span>
      </div>
      <div>
        {{ transfer.from_account }}
      </div>
    </div>
    <AppSelect v-model="selectedAccountId"
               label="Transfer go to:"
               placeholder="Choose account"
               :options="accountOptions"
               searchable
    />
    <template #footer>
      <div class="flex items-center justify-between gap-3">
        <div class="text-xs text-zinc-500 dark:text-zinc-400">
        </div>
        <div class="flex items-center gap-2">
          <button type="button"
                  @click="close"
                  class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
          >
            Cancel
          </button>
          <button type="button"
                  @click="onAccept"
                  class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                   disabled:opacity-30 disabled:cursor-not-allowed! hover:opacity-90 transition"
          >
            Accept
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>

<style scoped>

</style>