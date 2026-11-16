<script setup lang="ts">
import {computed, ref, watch} from "vue";
import axios from "axios";
import {Check, Clock, LoaderCircle, Plus, X} from "@lucide/vue";
import type {
  SharingGroupOut,
  SharingMemberOut,
  SharingSplitMode,
  SharingTermsOut,
  SharingTermsWrite,
  SharingZeroIncomePolicy,
} from "@api/sharing.ts";
import {useSharingStore} from "@stores/sharing.ts";
import {getLocale} from "@utils/locale.ts";
import SlidingTabs, {type SlidingTabItem} from "@components/inputs/SlidingTabs.vue";
import SharingGroupProposeTermsModal
  from "@views/dashboard/shared/components/sharingGroupDetails/components/SharingGroupProposeTermsModal.vue";

type TermsTab = 'current' | 'upcoming' | 'pending'

const props = defineProps<{
  group: SharingGroupOut
  selectedPeriodId: string | null
  getMember: (userPublicId: string | null) => SharingMemberOut | undefined
  getMemberName: (member: SharingMemberOut | undefined) => string
  getInitials: (member: SharingMemberOut) => string
}>()

const sharingStore = useSharingStore()


// --- LABELS -------------------------------------------------------------------------- //

const SPLIT_MODE_LABELS: Record<SharingSplitMode, string> = {
  equal: 'Equal',
  income_prorata: 'Income prorata',
  manual: 'Manual',
}

const ZERO_INCOME_LABELS: Record<SharingZeroIncomePolicy, string> = {
  reimburse: 'Reimburse',
  exclude: 'Exclude',
}

const formatDay = (value: string) => new Date(`${value.slice(0, 10)}T12:00:00`).toLocaleDateString(getLocale(), {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
})

const formatMonth = (value: string) => new Date(`${value}T12:00:00`).toLocaleDateString(getLocale(), {
  month: 'long',
  year: 'numeric',
})

const errorMessage = (error: unknown, fallback: string) => {
  if (axios.isAxiosError(error) && typeof error.response?.data?.detail === 'string') return error.response.data.detail
  return fallback
}


// --- TABS ---------------------------------------------------------------------------- //

const tabs = computed<SlidingTabItem<TermsTab>[]>(() => [
  {id: 'current', label: 'Current'},
  ...(props.group.upcoming_terms ? [{id: 'upcoming' as const, label: 'Upcoming'}] : []),
  ...(props.group.pending_terms ? [{id: 'pending' as const, label: 'Pending vote'}] : []),
])

const activeTab = ref<TermsTab>('current')

// A proposal waiting for votes is what the members need to see first.
watch(() => props.group.pending_terms?.public_id, (pendingId) => {
  activeTab.value = pendingId ? 'pending' : 'current'
}, {immediate: true})

// Fall back on the current rules once the displayed ones are gone (accepted, rejected...).
watch(tabs, (list) => {
  if (!list.some(tab => tab.id === activeTab.value)) activeTab.value = 'current'
})

const displayedTerms = computed<SharingTermsOut | null>(() => {
  switch (activeTab.value) {
    case 'upcoming':
      return props.group.upcoming_terms
    case 'pending':
      return props.group.pending_terms
    default:
      return props.group.current_terms
  }
})


// --- DISPLAYED TERMS ----------------------------------------------------------------- //

const activeMembers = computed(() => props.group.members.filter(member => member.status === 'active'))

const shareLabel = (terms: SharingTermsOut, weight: string | null) => {
  if (terms.split_mode === 'manual') return `${Number(weight ?? 0)} %`
  if (terms.split_mode === 'equal') return `${Math.round(100 / Math.max(terms.shares.length, 1) * 100) / 100} %`
  return 'By income'
}

// Rules aimed at a past period only govern that period: the backend does not expose the flag, the target tells it.
const scopeLabel = (terms: SharingTermsOut) => {
  const target = props.group.periods.find(period => period.starts_on === terms.effective_from)
  const today = new Date().toLocaleDateString('en-CA')
  if (target && target.ends_on < today) return `${formatMonth(terms.effective_from)} only`
  return `From ${formatMonth(terms.effective_from)}`
}

// What a pending proposal changes compared to the rules in force, shown next to each field.
const changes = computed(() => {
  const pending = props.group.pending_terms
  const current = props.group.current_terms
  if (activeTab.value !== 'pending' || !pending || !current) return {splitMode: null, zeroIncome: null}

  return {
    splitMode: pending.split_mode !== current.split_mode ? SPLIT_MODE_LABELS[current.split_mode] : null,
    zeroIncome: pending.split_mode === 'income_prorata' && current.split_mode === 'income_prorata'
    && pending.zero_income_policy !== current.zero_income_policy
        ? ZERO_INCOME_LABELS[current.zero_income_policy]
        : null,
  }
})


// --- VOTES --------------------------------------------------------------------------- //

const voteOf = (terms: SharingTermsOut, userPublicId: string) =>
    terms.votes.find(vote => vote.user_public_id === userPublicId) ?? null

const approvals = computed(() => {
  const pending = props.group.pending_terms
  if (!pending) return 0
  return activeMembers.value.filter(member => voteOf(pending, member.user_public_id)?.approved).length
})

const me = computed(() => props.group.members.find(member => member.is_me))

const canVote = computed(() => {
  const pending = props.group.pending_terms
  if (!pending || !me.value || me.value.status !== 'active' || props.group.archived_at) return false
  return voteOf(pending, me.value.user_public_id) === null
})

const isVoting = ref(false)
const voteError = ref('')

const vote = async (approved: boolean) => {
  const pending = props.group.pending_terms
  if (!pending || isVoting.value) return

  isVoting.value = true
  voteError.value = ''
  try {
    await sharingStore.voteSharingTerms(props.group.public_id, pending.public_id, {approved})
    await sharingStore.fetchSharingGroups()
    await sharingStore.fetchClosures(props.group.public_id)
  } catch (error) {
    voteError.value = errorMessage(error, 'Unable to record your vote.')
  } finally {
    isVoting.value = false
  }
}


// --- PROPOSAL ------------------------------------------------------------------------ //

const isProposeModalOpen = ref(false)
const isProposing = ref(false)
const proposeError = ref('')

const canPropose = computed(() =>
    !props.group.pending_terms && me.value?.status === 'active' && !props.group.archived_at,
)

const openProposeModal = () => {
  proposeError.value = ''
  isProposeModalOpen.value = true
}

const propose = async (payload: SharingTermsWrite) => {
  isProposing.value = true
  proposeError.value = ''
  try {
    await sharingStore.proposeSharingTerms(props.group.public_id, payload)
    await sharingStore.fetchSharingGroups()
    isProposeModalOpen.value = false
  } catch (error) {
    proposeError.value = errorMessage(error, 'Unable to propose these rules.')
  } finally {
    isProposing.value = false
  }
}
</script>

<template>
  <section class="flex flex-col gap-3">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3">
        <h2 class="text-sm font-semibold text-zinc-800 dark:text-zinc-200">
          Rules
        </h2>
        <SlidingTabs v-if="tabs.length > 1"
                     :items="tabs"
                     v-model="activeTab"/>
      </div>

      <button
          type="button"
          :disabled="!canPropose"
          :title="group.pending_terms ? 'A proposal is already waiting for votes' : undefined"
          @click="openProposeModal"
          class="flex items-center gap-1.5 rounded-full px-4 py-2 text-sm font-medium text-white
             bg-indigo-600 dark:bg-indigo-700 shadow-sm transition duration-200 hover:brightness-110
             disabled:opacity-30 disabled:cursor-not-allowed"
      >
        <Plus :size="16"/>
        Propose rules
      </button>
    </div>

    <div class="rounded-2xl border border-zinc-200 bg-white/70 p-4 dark:border-white/10 dark:bg-zinc-900/70">
      <p v-if="!displayedTerms" class="text-sm text-zinc-500 dark:text-zinc-400">
        No rules in force.
      </p>

      <div v-else class="flex flex-col gap-4">
        <!-- Rules -->
        <div class="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
          <div>
            <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">Split</p>
            <p class="mt-1 text-sm font-semibold text-zinc-900 dark:text-white">
              {{ SPLIT_MODE_LABELS[displayedTerms.split_mode] }}
            </p>
            <p v-if="changes.splitMode" class="text-xs text-zinc-500 line-through">
              {{ changes.splitMode }}
            </p>
          </div>

          <div>
            <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">Applies</p>
            <p class="mt-1 text-sm font-semibold capitalize text-zinc-900 dark:text-white">
              {{ scopeLabel(displayedTerms) }}
            </p>
          </div>

          <div v-if="displayedTerms.split_mode === 'income_prorata'">
            <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">Without income</p>
            <p class="mt-1 text-sm font-semibold text-zinc-900 dark:text-white"
               :title="displayedTerms.zero_income_policy === 'reimburse'
                  ? 'A member without income owes nothing, what they pay is reimbursed'
                  : 'What a member without income pays is left out of the split'">
              {{ ZERO_INCOME_LABELS[displayedTerms.zero_income_policy] }}
            </p>
            <p v-if="changes.zeroIncome" class="text-xs text-zinc-500 line-through">
              {{ changes.zeroIncome }}
            </p>
          </div>

          <div>
            <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">
              {{ activeTab === 'pending' ? 'Proposed by' : 'Accepted on' }}
            </p>
            <p class="mt-1 truncate text-sm font-semibold text-zinc-900 dark:text-white">
              <template v-if="activeTab === 'pending'">
                {{ getMemberName(getMember(displayedTerms.proposed_by_public_id)) }}
                <span class="text-xs font-normal text-zinc-500">· {{ formatDay(displayedTerms.created_at) }}</span>
              </template>
              <template v-else>
                {{ formatDay(displayedTerms.decided_at ?? displayedTerms.created_at) }}
              </template>
            </p>
          </div>
        </div>

        <!-- Shares, with each member's vote on a pending proposal -->
        <div class="flex flex-wrap gap-2">
          <div v-for="share in displayedTerms.shares"
               :key="share.user_public_id"
               class="flex items-center gap-2 rounded-full border border-zinc-200 bg-white py-1 pl-1 pr-3
                      dark:border-white/10 dark:bg-white/5">
            <div class="flex h-6 w-6 shrink-0 items-center justify-center overflow-hidden rounded-full
                        bg-zinc-200 text-[10px] font-semibold text-zinc-600 dark:bg-zinc-700 dark:text-zinc-300">
              <img v-if="getMember(share.user_public_id)?.avatar_url"
                   :src="getMember(share.user_public_id)!.avatar_url!"
                   :alt="getMemberName(getMember(share.user_public_id))"
                   class="h-full w-full object-cover">
              <span v-else-if="getMember(share.user_public_id)">
                {{ getInitials(getMember(share.user_public_id)!) }}
              </span>
              <span v-else>?</span>
            </div>

            <span class="text-xs text-zinc-700 dark:text-zinc-300">
              {{ getMemberName(getMember(share.user_public_id)) }}
            </span>
            <span class="text-xs font-semibold tabular-nums text-zinc-900 dark:text-white">
              {{ shareLabel(displayedTerms, share.weight) }}
            </span>

            <template v-if="activeTab === 'pending'">
              <Check v-if="voteOf(displayedTerms, share.user_public_id)?.approved"
                     :size="14" class="text-emerald-500"/>
              <X v-else-if="voteOf(displayedTerms, share.user_public_id)"
                 :size="14" class="text-rose-500"/>
              <Clock v-else :size="14" class="text-zinc-400"/>
            </template>
          </div>
        </div>

        <!-- Vote -->
        <div v-if="activeTab === 'pending'"
             class="flex flex-wrap items-center justify-between gap-3 border-t border-zinc-100 pt-3 dark:border-white/5">
          <p class="text-xs text-zinc-500 dark:text-zinc-400">
            {{ approvals }} / {{ activeMembers.length }} approvals · the rules apply once every member approves,
            a single refusal rejects them.
          </p>

          <div v-if="canVote" class="flex items-center gap-2">
            <LoaderCircle v-if="isVoting" :size="16" class="animate-spin text-zinc-500"/>
            <button type="button"
                    :disabled="isVoting"
                    @click="vote(false)"
                    class="flex items-center gap-1.5 rounded-full px-4 py-1.5 text-sm text-rose-500 transition
                           hover:bg-rose-50 disabled:opacity-30 dark:hover:bg-rose-500/10">
              <X :size="14"/>
              Reject
            </button>
            <button type="button"
                    :disabled="isVoting"
                    @click="vote(true)"
                    class="flex items-center gap-1.5 rounded-full bg-emerald-600 px-4 py-1.5 text-sm font-medium
                           text-white transition hover:brightness-110 disabled:opacity-30">
              <Check :size="14"/>
              Approve
            </button>
          </div>
          <p v-else-if="me && voteOf(displayedTerms, me.user_public_id)"
             class="text-xs font-medium"
             :class="voteOf(displayedTerms, me.user_public_id)!.approved ? 'text-emerald-500' : 'text-rose-500'">
            You {{ voteOf(displayedTerms, me.user_public_id)!.approved ? 'approved' : 'rejected' }} these rules
          </p>
        </div>

        <p v-if="voteError" class="text-xs text-rose-400">{{ voteError }}</p>
      </div>
    </div>

    <SharingGroupProposeTermsModal v-model="isProposeModalOpen"
                                   :group="group"
                                   :selected-period-id="selectedPeriodId"
                                   :members="activeMembers"
                                   :get-member-name="getMemberName"
                                   :loading="isProposing"
                                   :error="proposeError"
                                   @propose="propose"/>
  </section>
</template>
