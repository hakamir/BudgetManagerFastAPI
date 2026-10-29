<script setup lang="ts">
import {computed, ref, watch} from "vue";
import BaseModal from "@components/modal/BaseModal.vue";
import AppSelect, {type SelectOption} from "@components/inputs/AppSelect.vue";
import SlidingTabs from "@components/inputs/SlidingTabs.vue";
import NumberInput from "@components/inputs/NumberInput.vue";
import {LoaderCircle} from "@lucide/vue";
import type {
  SharingGroupOut,
  SharingMemberOut,
  SharingSplitMode,
  SharingTermsWrite,
  SharingZeroIncomePolicy,
} from "@api/sharing.ts";
import {getLocale} from "@utils/locale.ts";

const props = defineProps<{
  modelValue: boolean
  group: SharingGroupOut
  selectedPeriodId: string | null
  members: SharingMemberOut[] // active members: the shares cover exactly them
  getMemberName: (member: SharingMemberOut | undefined) => string
  loading: boolean
  error: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  propose: [payload: SharingTermsWrite]
}>()

const close = () => {
  emit('update:modelValue', false)
}

const today = () => new Date().toLocaleDateString('en-CA') // YYYY-MM-DD, local


// --- TARGET PERIOD ------------------------------------------------------------------- //

// A closed period has frozen balances: only the open ones can take new rules.
const openPeriods = computed(() => props.group.periods
    .filter(period => period.status === 'open')
    .sort((a, b) => a.starts_on.localeCompare(b.starts_on)))

const periodOptions = computed<SelectOption[]>(() => openPeriods.value.map(period => ({
  value: period.public_id,
  label: new Date(`${period.starts_on}T12:00:00`).toLocaleDateString(getLocale(), {month: 'long', year: 'numeric'}),
})))

const targetPeriodId = ref<string | undefined>(undefined)

const targetPeriod = computed(() => openPeriods.value.find(period => period.public_id === targetPeriodId.value) ?? null)

// A past period takes rules of its own, the current and the future ones take them from their start on.
const isPeriodOnly = computed(() => !!targetPeriod.value && targetPeriod.value.ends_on < today())


// --- RULES --------------------------------------------------------------------------- //

const splitMode = ref<SharingSplitMode>('equal')
const zeroIncomePolicy = ref<SharingZeroIncomePolicy>('reimburse')

// Manual weights, in percent, by member.
const weights = ref<Record<string, number>>({})

// An even split to start from, the cents left over going to the first member.
const resetWeights = () => {
  const count = props.members.length
  if (!count) return

  const base = Math.floor(10000 / count)
  weights.value = Object.fromEntries(props.members.map((member, index) => [
    member.user_public_id,
    (base + (index === 0 ? 10000 - base * count : 0)) / 100,
  ]))
}

const totalWeightCents = computed(() => props.members.reduce(
    (sum, member) => sum + Math.round((weights.value[member.user_public_id] ?? 0) * 100), 0,
))

// Sets the weight of one member and spreads what is left (100 % minus this weight) over the others,
// proportionally to what they had. Done in cents, so the total is always exactly 100 %.
const setWeight = (memberId: string, value: number | null | undefined) => {
  const parsed = Number(value ?? 0)
  const others = props.members.filter(member => member.user_public_id !== memberId)

  // Alone in the group: this member necessarily owns everything.
  const cents = others.length
      ? Math.min(10000, Math.max(0, Math.round((Number.isFinite(parsed) ? parsed : 0) * 100)))
      : 10000
  const remaining = 10000 - cents

  const next: Record<string, number> = {[memberId]: cents}

  if (others.length) {
    const currents = others.map(member => Math.round((weights.value[member.user_public_id] ?? 0) * 100))
    const currentsTotal = currents.reduce((sum, c) => sum + c, 0)

    // Exact (fractional) part of each other member, evenly split when they all stand at 0.
    const exact = currents.map(c => currentsTotal > 0 ? remaining * c / currentsTotal : remaining / others.length)
    const floors = exact.map(Math.floor)

    // Largest remainder method: the cents lost by rounding go to the biggest fractions.
    let leftover = remaining - floors.reduce((sum, c) => sum + c, 0)
    const order = exact
        .map((e, index) => ({index, fraction: e - Math.floor(e)}))
        .sort((a, b) => b.fraction - a.fraction)
    for (const {index} of order) {
      if (leftover <= 0) break
      floors[index] += 1
      leftover -= 1
    }

    others.forEach((member, index) => {
      next[member.user_public_id] = floors[index]
    })
  }

  weights.value = Object.fromEntries(props.members.map(member => [
    member.user_public_id,
    (next[member.user_public_id] ?? 0) / 100,
  ]))
}

const onSliderInput = (memberId: string, event: Event) => {
  setWeight(memberId, Number((event.target as HTMLInputElement).value))
}

const isValid = computed(() => {
  if (!targetPeriod.value) return false
  if (splitMode.value === 'manual') return totalWeightCents.value === 10000
  return true
})

const submit = () => {
  if (!isValid.value || !targetPeriodId.value || props.loading) return

  emit('propose', {
    target_period_public_id: targetPeriodId.value,
    split_mode: splitMode.value,
    zero_income_policy: splitMode.value === 'income_prorata' ? zeroIncomePolicy.value : null,
    shares: splitMode.value === 'manual'
        ? props.members.map(member => ({
          user_public_id: member.user_public_id,
          weight: (weights.value[member.user_public_id] ?? 0).toFixed(2),
        }))
        : [],
  })
}


// --- LIFECYCLE ----------------------------------------------------------------------- //

// Start from the rules in force and the period being looked at, when it can still take rules.
watch(() => props.modelValue, (isOpen) => {
  if (!isOpen) return

  const current = props.group.current_terms
  splitMode.value = current?.split_mode ?? 'equal'
  zeroIncomePolicy.value = current?.zero_income_policy ?? 'reimburse'

  resetWeights()
  if (current?.split_mode === 'manual') {
    for (const share of current.shares) {
      if (share.user_public_id in weights.value) weights.value[share.user_public_id] = Number(share.weight ?? 0)
    }
  }

  const preferred = [props.selectedPeriodId, props.group.current_period_public_id]
      .find(id => openPeriods.value.some(period => period.public_id === id))
  targetPeriodId.value = preferred ?? openPeriods.value[0]?.public_id
}, {immediate: true})
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      :title="`Propose rules to ${group.name}`"
      max-width="max-w-lg"
  >
    <div class="flex flex-col gap-5">
      <p class="text-sm text-zinc-500 dark:text-zinc-400">
        Every active member has to approve the rules before they apply. Your own approval is counted right away.
      </p>

      <!-- Target period -->
      <div class="flex flex-col gap-2">
        <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">Period</p>
        <AppSelect v-model="targetPeriodId"
                   :options="periodOptions"
                   placeholder="Choose period"/>
        <p v-if="targetPeriod" class="text-xs text-zinc-500 dark:text-zinc-400">
          {{
            isPeriodOnly
                ? 'This period is over: the rules will apply to it alone.'
                : 'The rules will apply to this period and every open period after it.'
          }}
        </p>
        <p v-if="!openPeriods.length" class="text-xs text-rose-400">
          No open period can take new rules.
        </p>
      </div>

      <!-- Split mode -->
      <div class="flex flex-col gap-2">
        <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">Split</p>
        <div class="flex">
          <SlidingTabs :items="[
                          {id: 'equal', label: 'Equal'},
                          {id: 'income_prorata', label: 'Income prorata'},
                          {id: 'manual', label: 'Manual'},
                       ]"
                       v-model="splitMode"/>
        </div>
        <p class="text-xs text-zinc-500 dark:text-zinc-400">
          <template v-if="splitMode === 'equal'">Each member owes the same part of the expenses.</template>
          <template v-else-if="splitMode === 'income_prorata'">
            Each member owes in proportion to the incomes they allocated to the period.
          </template>
          <template v-else>Each member owes the percentage you set below.</template>
        </p>
      </div>

      <!-- Zero income policy -->
      <div v-if="splitMode === 'income_prorata'" class="flex flex-col gap-2">
        <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">Member without income</p>
        <div class="flex">
          <SlidingTabs :items="[{id: 'reimburse', label: 'Reimburse'}, {id: 'exclude', label: 'Exclude'}]"
                       v-model="zeroIncomePolicy"/>
        </div>
        <p class="text-xs text-zinc-500 dark:text-zinc-400">
          {{
            zeroIncomePolicy === 'reimburse'
                ? 'They owe nothing, and what they pay is reimbursed by the others.'
                : 'What they pay is left out of the split.'
          }}
        </p>
      </div>

      <!-- Manual weights -->
      <div v-if="splitMode === 'manual'" class="flex flex-col gap-2">
        <div class="flex items-center justify-between">
          <p class="text-xs font-medium uppercase tracking-wide text-zinc-500">Shares</p>
          <button type="button"
                  @click="resetWeights"
                  class="text-xs px-2.5 py-1 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition">
            Split evenly
          </button>
        </div>

        <div class="flex flex-col divide-y divide-zinc-100 rounded-xl border border-zinc-200
                    dark:divide-white/5 dark:border-white/10">
          <div v-for="member in members"
               :key="member.user_public_id"
               class="flex flex-col gap-2 px-4 py-3">
            <div class="flex items-center justify-between gap-3">
              <span class="truncate text-sm text-zinc-900 dark:text-white">
                {{ getMemberName(member) }}
                <span v-if="member.is_me" class="text-xs text-zinc-500">(you)</span>
              </span>
              <div class="flex items-center gap-1.5">
                <NumberInput :model-value="weights[member.user_public_id]"
                             @update:model-value="(v) => setWeight(member.user_public_id, v)"
                             :min="0"
                             :max="100"
                             :step="1"/>
                <span class="text-sm text-zinc-500">%</span>
              </div>
            </div>

            <!-- Slider: the others adapt so that the total stays at 100 % -->
            <div class="relative h-6">
              <div class="absolute inset-x-0 top-1/2 h-3 -translate-y-1/2 overflow-hidden rounded-full
                          bg-zinc-100 dark:bg-white/5">
                <div class="absolute inset-y-0 left-0 bg-emerald-500 transition-[width] duration-75"
                     :style="{width: `${weights[member.user_public_id] ?? 0}%`}"/>
              </div>

              <input type="range"
                     min="0"
                     max="100"
                     step="1"
                     :value="weights[member.user_public_id] ?? 0"
                     @input="onSliderInput(member.user_public_id, $event)"
                     class="share-slider absolute inset-0 h-6 w-full cursor-pointer appearance-none bg-transparent"/>
            </div>
          </div>
        </div>

        <p class="text-xs tabular-nums"
           :class="totalWeightCents === 10000 ? 'text-zinc-500 dark:text-zinc-400' : 'text-rose-400'">
          Total: {{ totalWeightCents / 100 }} % {{ totalWeightCents === 10000 ? '' : '(must be 100 %)' }}
        </p>
      </div>

      <p v-if="error" class="text-sm text-rose-400">{{ error }}</p>
    </div>

    <template #footer>
      <div class="flex items-center justify-end gap-2">
        <button
            type="button"
            @click="close"
            class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
        >
          Cancel
        </button>
        <button
            type="button"
            :disabled="!isValid || loading"
            @click="submit"
            class="flex items-center gap-2 text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white
                   dark:bg-white dark:text-zinc-900 disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
        >
          <LoaderCircle v-if="loading" :size="14" class="animate-spin"/>
          Propose
        </button>
      </div>
    </template>
  </BaseModal>
</template>

<style scoped>
.share-slider::-webkit-slider-runnable-track {
  background: transparent;
}

.share-slider::-moz-range-track {
  background: transparent;
}

.share-slider::-webkit-slider-thumb {
  appearance: none;
  height: 1.25rem;
  width: 1.25rem;
  border-radius: 9999px;
  background: white;
  border: 2px solid var(--color-emerald-500);
  box-shadow: 0 1px 3px rgb(0 0 0 / 0.25);
}

.share-slider::-moz-range-thumb {
  height: 1rem;
  width: 1rem;
  border-radius: 9999px;
  background: white;
  border: 2px solid var(--color-emerald-500);
  box-shadow: 0 1px 3px rgb(0 0 0 / 0.25);
}
</style>