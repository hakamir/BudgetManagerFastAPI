<script setup lang="ts">
import type {
  SharingClosureStatus,
  SharingGroupOut,
  SharingMemberOut,
  SharingPeriodOut, SharingSettlementStatus,
  SharingSuggestedTransferOut, SharingTransferOut
} from "@api/sharing.ts";
import {computed} from "vue";
import {useSharingStore} from "@stores/sharing.ts";
import {formatDate, formatMoney} from "@utils/format.ts";
import {ArrowRight, ChevronRight, Trash} from "@lucide/vue";
import MemberPill from "@views/dashboard/shared/components/sharingGroupDetails/components/MemberPill.vue";

const props = defineProps<{
  group: SharingGroupOut
  periods: SharingPeriodOut[]
  selectedPeriod: SharingPeriodOut | null
  getMember: (userPublicId: string | null) => SharingMemberOut | undefined
  getMemberName: (member: SharingMemberOut | undefined) => string
  getInitials: (member: SharingMemberOut) => string
}>()

const emit = defineEmits<{
  'create': []
  'resume': [closureId: string]
  'cancel': [closureId: string]
  'withdrawTransfer': [transferId: string]
  'openTransferModal': [transfer: SharingSuggestedTransferOut]
  'openTransferAcceptModal': [transfer: SharingTransferOut]
  'openConfirmClosureModal': []
}>()

const sharingStore = useSharingStore()

// Current period's closure
const currentClosure = computed(() => {
  if (!props.selectedPeriod) return null
  return sharingStore.closures[props.selectedPeriod.public_id] ?? null
})

const currentUserPublicId = computed(() => props.group.members.find(member => member.is_me)?.user_public_id)

const currentUserHasConfirmedTransfer = computed(() => {
  if (!currentClosure.value || !currentUserPublicId.value) return false

  return currentClosure.value.confirmations.some(c => c.user_public_id === currentUserPublicId.value)
})

const canCreateClosure = computed(() => {
  if (props.group.archived_at) return false

  const isActiveMember = props.group.members.some(member =>
      member.is_me && member.status === "active",
  )

  if (!isActiveMember) return false

  const hasActiveClosure = props.periods.some(period => {
    const closure = sharingStore.closures[period.public_id]
    return closure?.status === "pending" || closure?.status === "suspended"
  })

  if (hasActiveClosure) return false

  const today = new Date().toISOString().slice(0, 10)

  const oldestOpenPeriod = [...props.periods]
      .filter(period => period.status === "open")
      .sort((a, b) => a.starts_on.localeCompare(b.starts_on))[0]

  return oldestOpenPeriod !== undefined && oldestOpenPeriod.ends_on < today
})

const closureStatusLabel = (status: SharingClosureStatus): string => {
  switch (status) {
    case "pending":
      return "Pending confirmation"
    case "suspended":
      return "Suspended"
    case "completed":
      return "Completed"
    case "cancelled":
      return "Cancelled"
  }
}

const closureStatusClass = (status: SharingClosureStatus): string => {
  switch (status) {
    case "pending":
      return "bg-amber-500/10 text-amber-400 border-amber-500/20"
    case "suspended":
      return "text-orange-400"
    case "completed":
      return "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
    case "cancelled":
      return "bg-red-500/10 text-red-400 border-red-500/20"
  }
}

const transferStatusLabel = (status: SharingSettlementStatus): string => {
  switch (status) {
    case "requested":
      return "Transfer requested"
    case "awaiting_confirmation":
      return "Awaiting closure confirmation"
    case "confirmed":
      return "Confirmed"
    case "cancelled":
      return "Cancelled"
  }
}

const transferStatusClass = (status: SharingSettlementStatus): string => {
  switch (status) {
    case "requested":
      return "bg-amber-500/10 text-amber-400 border-amber-500/20"
    case "awaiting_confirmation":
      return "bg-zinc-500/10 text-zinc-400 border-zinc-500/20"
    case "confirmed":
      return "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
    case "cancelled":
      return "bg-red-500/10 text-red-400 border-red-500/20"
  }
}

const onCreate = () => {
  emit('create')
}

const onResume = () => {
  if (!currentClosure.value) return
  emit('resume', currentClosure.value.public_id)
}

const onCancel = () => {
  if (!currentClosure.value) return
  emit('cancel', currentClosure.value.public_id)
}

const canCancelClosure = computed(() => {
  return currentClosure.value?.status !== 'completed'
})

const isClosureCreator = computed(() => {
  return props.group.members.find(member => member.is_me)?.user_public_id === currentClosure.value?.created_by_public_id
})

const canDeclareTransfer = (transfer: SharingSuggestedTransferOut): boolean => {
  return transfer.from_user_public_id === currentUserPublicId.value && currentClosure.value?.status !== 'suspended'
}

const transferAmountClass = (transfer: SharingSuggestedTransferOut): string => {
  if (transfer.to_user_public_id === currentUserPublicId.value) {
    return 'text-emerald-500'
  }
  if (transfer.from_user_public_id === currentUserPublicId.value) {
    return 'text-red-500'
  }
  return 'text-zinc-500 dark:text-zinc-400'
}

const openTransferModal = (transfer: SharingSuggestedTransferOut) => {
  emit('openTransferModal', transfer)
}

const openTransferAcceptModal = (transfer: SharingTransferOut) => {
  emit('openTransferAcceptModal', transfer)
}

const onWithdrawTransfer = (transferId: string) => {
  emit('withdrawTransfer', transferId)
}

const canDeleteTransfer = (transfer: SharingTransferOut): boolean => {
  return isTransferCreator(transfer) && (transfer.status === 'requested')
}

const isTransferCreator = (transfer: SharingTransferOut): boolean => {
  return transfer.from_user_public_id === currentUserPublicId.value
}

const canAcceptTransfer = (transfer: SharingTransferOut): boolean => {
  return isTransferRecipient(transfer) && (transfer.status === 'requested') && currentClosure.value?.status !== 'suspended'
}

const isTransferRecipient = (transfer: SharingTransferOut): boolean => {
  return transfer.to_user_public_id === currentUserPublicId.value
}

const onConfirmClosure = () => {
  emit('openConfirmClosureModal')
}

</script>

<template>
  <!-- Closure section -->
  <section class="space-y-4">
    <template v-if="currentClosure">
      <div class="rounded-2xl border border-zinc-200 bg-white/70 p-4 dark:border-white/10 dark:bg-zinc-900/70
                  flex flex-col gap-2">
        <div class="flex items-center justify-between">
          <h3 class="text-xs font-medium uppercase tracking-wide text-zinc-500">
            Closure
          </h3>
          <div class="flex items-center gap-2">
            <span class="inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium"
                  :class="closureStatusClass(currentClosure.status)">
              {{ closureStatusLabel(currentClosure.status) }}
            </span>
            <div v-if="currentClosure.status === 'suspended'"
                 class="relative inline-flex">

              <!-- Pulsating glow -->
              <div class="absolute -inset-1 rounded-full
                bg-linear-to-r from-royalblue-400/50 via-royalblue-600 to-royalblue-400/50
                opacity-75 blur-sm animate-pulse">
              </div>

              <button @click="onResume"
                      class="relative rounded-full px-5 py-2 text-sm font-medium text-white
                       bg-royalblue-500 shadow-sm transition duration-200
                       hover:brightness-110">
                Resume
              </button>

            </div>
            <button v-if="canCancelClosure"
                    @click="onCancel"
                    class="relative overflow-hidden rounded-full px-5 py-2 text-sm font-medium text-white
                           bg-linear-to-r bg-orange-700 shadow-sm transition duration-200
                           hover:brightness-110"
            >
              <span class="relative z-10">Cancel</span>
            </button>
          </div>
        </div>
        <div class="grid grid-cols-1 md:grid-cols-3 2xl:grid-cols-4 gap-3 pb-4">

          <div class="flex flex-col gap-3 text-sm">
            <div class="grid grid-cols-2 gap-6">
              <div>
                <p class="text-zinc-400">Created on</p>
                <p>{{ formatDate(currentClosure.created_at) }}</p>
              </div>
              <div>
                <p class="text-zinc-400">Remainder policy</p>
                <p>{{ currentClosure.remainder_policy === 'carry' ? 'Carry forward' : 'Waive' }}</p>
              </div>
              <div>
                <p class="text-zinc-400">Created by</p>
                <p>
                  {{ getMemberName(getMember(currentClosure.created_by_public_id)) }}
                  <span v-if="isClosureCreator"
                        class="text-xs text-zinc-400">
                    (me)
                  </span>
                </p>
              </div>
            </div>
            <div class="flex flex-col gap-2">
              <p class="mb-2 text-sm text-zinc-400">Confirmations</p>
              <div v-for="member in group.members" :key="member.user_public_id"
                   class="flex items-center gap-2 text-sm">
                <MemberPill :member="member"
                            :memberName="getMemberName(getMember(member.user_public_id))"
                            :avatarUrl="getMember(member.user_public_id)?.avatar_url"
                            :initials="getInitials(getMember(member.user_public_id)!)"/>

                <span class="inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium"
                      :class="currentClosure.confirmations.some(c => c.user_public_id === member.user_public_id)
                    ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                    : 'bg-amber-500/10 text-amber-400 border-amber-500/20'">
                  {{
                    currentClosure.confirmations.some(c => c.user_public_id === member.user_public_id)
                        ? 'Confirmed'
                        : 'Pending'
                  }}
                </span>
              </div>
            </div>
          </div>

          <div class="grid grid-cols-1 col-span-2 2xl:col-span-3 xl:grid-cols-1 2xl:grid-cols-2 gap-4">
            <div class="rounded-2xl border border-zinc-200 bg-white/70 p-4 dark:border-white/10 dark:bg-zinc-800/50">
              <h3 class="font-semibold">Remaining balances</h3>
              <div v-if="currentClosure.residuals.length" class="space-y-2">
                <div v-for="residual in currentClosure.residuals"
                     :key="residual.user_public_id"
                     class="flex justify-between text-sm">
                  <MemberPill :member="getMember(residual.user_public_id)"
                              :memberName="getMemberName(getMember(residual.user_public_id))"
                              :avatarUrl="getMember(residual.user_public_id)?.avatar_url"
                              :initials="getInitials(getMember(residual.user_public_id)!)"/>

                  <span>{{ formatMoney(Number(residual.amount)) }}</span>
                </div>
              </div>
              <p v-else class="text-sm text-zinc-400">No remaining balance.</p>
            </div>

            <div v-if="currentClosure.suggested_transfers.length" class="space-y-2">
              <template v-for="transfer in currentClosure.suggested_transfers"
                        :key="`${transfer.from_user_public_id}-${transfer.to_user_public_id}`">
                <button type="button"
                        :disabled="!canDeclareTransfer(transfer)"
                        @click="openTransferModal(transfer)"
                        class="group flex w-full items-center justify-between gap-3 rounded-xl border p-2.5 text-sm transition-colors"
                        :class="canDeclareTransfer(transfer)
                            ? 'border-red-500/20 bg-red-500/5 hover:border-red-500/40 hover:bg-red-500/10 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-red-500'
                            : 'border-zinc-200/70 bg-zinc-50/50 dark:border-white/5 dark:bg-zinc-900/20 cursor-default!'"
                >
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

                  <span class="flex shrink-0 items-center gap-2">
                  <span class="font-semibold tabular-nums"
                        :class="transferAmountClass(transfer)"
                  >
                    {{ formatMoney(Number(transfer.amount)) }}
                  </span>

                    <ChevronRight
                        v-if="canDeclareTransfer(transfer)"
                        :size="16"
                        class="text-red-500 transition-transform group-hover:translate-x-0.5"
                    />
                  </span>
                </button>
              </template>
            </div>

            <div class="rounded-2xl border border-zinc-200 bg-white/70 p-4 dark:border-white/10 dark:bg-zinc-800/50">
              <h3 class="font-semibold mb-2">Declared transfers</h3>
              <div v-if="currentClosure.transfers.length" class="space-y-3">
                <!-- Declare transfer button -->
                <button v-for="transfer in currentClosure.transfers"
                        :key="transfer.public_id"
                        @click="openTransferAcceptModal(transfer)"
                        :disabled="!canAcceptTransfer(transfer)"
                        class="group relative w-full items-center rounded-xl border p-2.5 text-sm transition"
                        :class="canAcceptTransfer(transfer)
                            ? 'border-emerald-500/20 bg-emerald-500/5 hover:border-emerald-500/40 hover:bg-emerald-500/10 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-500'
                            : 'border-zinc-200/70 bg-zinc-50/50 dark:border-white/5 dark:bg-zinc-900/20 cursor-default!'"
                >
                  <span class="flex items-center justify-between">
                    <!-- Members -->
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
                    <!-- Amount -->
                    <span class="flex shrink-0 items-center gap-2">
                      <span class="font-semibold tabular-nums"
                            :class="transferAmountClass(transfer)"
                      >
                        {{ formatMoney(Number(transfer.amount)) }}
                      </span>

                      <ChevronRight v-if="canAcceptTransfer(transfer)"
                                    :size="16"
                                    class="text-emerald-500 transition-transform group-hover:translate-x-0.5"
                      />
                    </span>
                  </span>
                  <!-- Date and status -->
                  <span class="flex items-center justify-end gap-4">
                    <span class="flex justify-between text-xs text-zinc-400">
                      {{ formatDate(transfer.transferred_on) }}
                    </span>
                    <span class="inline-flex rounded-full border px-2 py-0.5 text-[11px] font-medium"
                          :class="transferStatusClass(transfer.status)">
                      {{ transferStatusLabel(transfer.status) }}
                    </span>
                  </span>
                  <!-- Delete button (top right) -->
                  <button v-if="canDeleteTransfer(transfer)"
                          @click.stop="onWithdrawTransfer(transfer.public_id)"
                          class="absolute -top-2 -right-2 group-hover:opacity-100 opacity-0 border rounded-full p-2
                   border-zinc-200 bg-white hover:border-zinc-300
                   dark:border-white/10 dark:bg-zinc-900/70 dark:hover:border-orange-600/70 dark:hover:bg-orange-600/10
                   transition group/delete">
                    <Trash :size="16" class="group-hover/delete:text-orange-600 transition"/>
                  </button>
                </button>
              </div>
            </div>
          </div>
          <div v-if="currentClosure.unsettled_departure_user_public_ids.length"
               class="rounded-lg border border-amber-700/50 p-4 space-y-2">
            <h3 class="font-semibold">Unsettled departures</h3>
            <p v-for="userId in currentClosure.unsettled_departure_user_public_ids"
               :key="userId" class="text-sm">
              {{ getMemberName(getMember(userId)) }}
            </p>
          </div>
        </div>
        <div v-if="!currentUserHasConfirmedTransfer"
            class="flex justify-end">
          <button @click="onConfirmClosure"
                  :disabled="currentClosure.status === 'suspended'"
                  class="relative overflow-hidden rounded-full px-5 py-2 text-sm font-medium text-white
                       bg-linear-to-r bg-royalblue-500 shadow-sm transition duration-200 disabled:opacity-50
                       disabled:cursor-not-allowed! hover:brightness-110"
          >
            <span class="relative z-10">Confirm closure</span>
          </button>
        </div>
      </div>
    </template>

    <template v-else-if="canCreateClosure">
      <button
          @click="onCreate"
          class="relative overflow-hidden rounded-full px-5 py-2 text-sm font-medium text-white
             bg-linear-to-r bg-royalblue-500 shadow-sm transition duration-200
             hover:brightness-110"
      >
        <span class="relative z-10">Create closure</span>
      </button>
    </template>
  </section>
</template>
