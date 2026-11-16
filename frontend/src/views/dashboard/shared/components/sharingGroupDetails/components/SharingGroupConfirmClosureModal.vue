<script setup lang="ts">
import BaseModal from "@components/modal/BaseModal.vue";
import type {
  SharingClosureOut,
  SharingGroupOut,
  SharingMemberOut,
  SharingSuggestedTransferOut,
  SharingTransferOut
} from "@api/sharing.ts";
import {ref, computed} from "vue";
import {TriangleAlert, ArrowRight, Check} from "@lucide/vue";
import {formatMoney} from "@utils/format.ts";
import MemberPill from "@views/dashboard/shared/components/sharingGroupDetails/components/MemberPill.vue";
import CheckboxField from "@components/inputs/CheckboxField.vue";

const props = defineProps<{
  submitting: boolean
  group: SharingGroupOut
  closure: SharingClosureOut
  getMember: (userPublicId: string | null) => SharingMemberOut | undefined
  getMemberName: (member: SharingMemberOut | undefined) => string
  getInitials: (member: SharingMemberOut) => string
  modelValue: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  'confirm': []
}>()

const close = () => {
  emit('update:modelValue', false)
}

const onConfirm = () => {
  emit('confirm')
}

const currentMember = computed(() => {
  return props.group.members.find(m => m.user_public_id && m.is_me)
})

const currentUserPublicId = computed(() => currentMember.value?.user_public_id)

const currentMemberSuggestedTransfers = computed<SharingSuggestedTransferOut[]>(() => {
  const userPublicId = currentUserPublicId.value

  if (!userPublicId) return []

  return props.closure.suggested_transfers.filter(
      t => t.from_user_public_id === userPublicId || t.to_user_public_id === userPublicId
  )
})

const currentMemberTransfers = computed<SharingTransferOut[]>(() => {
  const userPublicId = currentUserPublicId.value

  if (!userPublicId) return []

  return props.closure.transfers.filter(
      t => ['requested'].includes(t.status) &&
          (
              t.from_user_public_id === userPublicId || t.to_user_public_id === userPublicId
          )
  )
})
const isTransferReceiver = (transfer: SharingTransferOut) => {
  return transfer.to_user_public_id === currentUserPublicId.value
}

const transferRoleLabel = (transfer: SharingTransferOut) => {
  return isTransferReceiver(transfer)
      ? 'You need to confirm receipt'
      : 'Awaiting recipient confirmation'
}

const hasPendingItems = computed(() => {
  return currentMemberSuggestedTransfers.value.length > 0 ||
      currentMemberTransfers.value.length > 0
})

const validateConfirmation = ref(false)

const isValid = computed(() => {
  return !hasPendingItems.value || validateConfirmation.value
})
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      title="Closure confirmation"
      max-width="max-w-2xl"
  >
    <div v-if="hasPendingItems" class="space-y-5">
      <!-- Suggested transfers -->
      <div v-if="currentMemberSuggestedTransfers.length" class="space-y-3">
        <div class="flex items-center gap-2 text-sm font-medium text-orange-600 dark:text-orange-400">
          <TriangleAlert :size="16"/>
          Transfers not created
        </div>

        <p class="text-xs text-zinc-500 dark:text-zinc-400">
          These transfers are suggested by the closure but have not been created.
        </p>

        <div class="space-y-2">
          <div
              v-for="transfer in currentMemberSuggestedTransfers"
              :key="`${transfer.from_user_public_id}-${transfer.to_user_public_id}`"
              class="flex items-center justify-between gap-3 rounded-xl border border-orange-500/20 bg-orange-500/5 p-3 text-sm"
          >
            <div class="flex min-w-0 items-center gap-2">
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
            </div>

            <span class="shrink-0 font-semibold tabular-nums text-orange-600 dark:text-orange-400">
              {{ formatMoney(Number(transfer.amount)) }}
            </span>
          </div>
        </div>
      </div>

      <!-- Transfers awaiting confirmation -->
      <div v-if="currentMemberTransfers.length" class="space-y-3">
        <div class="flex items-center gap-2 text-sm font-medium text-blue-600 dark:text-blue-400">
          <TriangleAlert :size="16"/>
          Transfers awaiting validation
        </div>

        <p class="text-xs text-zinc-500 dark:text-zinc-400">
          These transfers have been created but are not yet confirmed.
        </p>

        <div class="space-y-2">
          <div v-for="transfer in currentMemberTransfers"
               :key="transfer.public_id"
               class="space-y-2 rounded-xl border border-blue-500/20 bg-blue-500/5 p-3"
          >
            <div class="flex items-center justify-between gap-3 text-sm">
              <div class="flex min-w-0 items-center gap-2">
                <MemberPill
                    :member="getMember(transfer.from_user_public_id)"
                    :memberName="getMemberName(getMember(transfer.from_user_public_id))"
                    :avatarUrl="getMember(transfer.from_user_public_id)?.avatar_url"
                    :initials="getInitials(getMember(transfer.from_user_public_id)!)"
                />

                <ArrowRight class="shrink-0 text-zinc-400" :size="15"/>

                <MemberPill
                    :member="getMember(transfer.to_user_public_id)"
                    :memberName="getMemberName(getMember(transfer.to_user_public_id))"
                    :avatarUrl="getMember(transfer.to_user_public_id)?.avatar_url"
                    :initials="getInitials(getMember(transfer.to_user_public_id)!)"
                />
              </div>

              <span class="shrink-0 font-semibold tabular-nums">
                {{ formatMoney(Number(transfer.amount)) }}
              </span>
            </div>

            <div class="text-xs text-blue-600 dark:text-blue-400">
              {{ transferRoleLabel(transfer) }}
            </div>
          </div>
        </div>
      </div>
    </div>
    <div v-else class="space-y-3">
      <div class="flex items-center gap-2 text-sm font-medium text-blue-600 dark:text-blue-400">
        <Check :size="16"/>
        You're good to go!
      </div>
    </div>

    <template #footer>
      <div class="flex items-center justify-between gap-3">
        <div v-if="hasPendingItems" class="text-xs text-zinc-500 dark:text-zinc-400">
          <CheckboxField v-model="validateConfirmation" label="I assume to skip those transfers."/>
        </div>

        <p v-else class="text-sm text-emerald-600 dark:text-emerald-400">
          All transfers concerning you have been validated.
        </p>

        <div class="flex items-center gap-2">
          <button type="button"
                  @click="close"
                  class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
          >
            Cancel
          </button>

          <button type="button"
                  :disabled="!isValid || submitting"
                  @click="onConfirm"
                  class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                   disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
          >
            Confirm
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>
