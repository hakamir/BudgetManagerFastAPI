<script setup lang="ts">
import BaseModal from "@components/modal/BaseModal.vue";
import {computed, onUnmounted, ref, watch} from "vue";
import AppSelect, {type SelectOption} from "@components/inputs/AppSelect.vue";
import MoneyInput from "@components/inputs/MoneyInput.vue";
import {useAccountStore} from "@stores/account.ts";
import {LoaderCircle, Wallet} from "@lucide/vue";
import LucideDynamicIcon from "@components/icons/LucideDynamicIcon.vue";
import type {TransactionOut} from "@api/transaction.ts";
import {useTransactionStore} from "@stores/transaction.ts";
import type {SharingGroupOut} from "@api/sharing.ts";
import {useSharingStore} from "@stores/sharing.ts";
import {formatDate, formatMoney} from "@utils/format.ts";
import {getLocale} from "@utils/locale.ts";

const props = defineProps<{
  modelValue: boolean
  group: SharingGroupOut | undefined
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  save: [transactionPublicId: string, amount: string]
  remove: [transactionPublicId: string]
}>()

const sharingStore = useSharingStore()
const accountStore = useAccountStore()
const transactionStore = useTransactionStore()

const close = () => {
  emit('update:modelValue', false)
}


// --- AMOUNTS ------------------------------------------------------------------------- //

// Every computation is done in cents: floats would let 0.1 + 0.2 slip past the cap.
const toCents = (value: number | string) => Math.round(Math.abs(Number(value)) * 100)

const money = (cents: number) => formatMoney(cents / 100, {
  locale: getLocale(),
  currency: props.group?.currency ?? 'EUR',
})

// Exact share for the layout of the bar, rounded one for the labels.
const share = (cents: number, total: number) => total ? cents / total * 100 : 0
const percent = (cents: number, total: number) => Math.round(share(cents, total) * 10) / 10

// Colors of the zones locked by the other groups, cycled when there are more groups than colors.
const LOCKED_COLORS = ['bg-sky-500', 'bg-violet-500', 'bg-amber-500', 'bg-rose-500', 'bg-cyan-500']


// --- ACCOUNT ------------------------------------------------------------------------- //

const selectedAccountId = ref<string | undefined>(undefined)

const accountOptions = computed<SelectOption[]>(() => accountStore.accounts.map((a) => ({
  value: a.public_id,
  label: a.label,
})))

watch(selectedAccountId, async (accountId) => {
  if (!accountId) return
  selectedTransactionId.value = null
  amount.value = null
  await transactionStore.setAccountFilter(accountId)
})


// --- TRANSACTIONS -------------------------------------------------------------------- //

const allocationsOf = (tx: TransactionOut) => {
  const others = tx.sharing_income_allocations.filter(a => a.group_public_id !== props.group?.public_id)
  const current = tx.sharing_income_allocations.find(a => a.group_public_id === props.group?.public_id)
  const incomeCents = toCents(tx.amount)
  const othersCents = others.reduce((sum, a) => sum + toCents(a.amount), 0)

  return {
    others,
    incomeCents,
    othersCents,
    currentCents: current ? toCents(current.amount) : null,
    maxCents: Math.max(0, incomeCents - othersCents),
  }
}

// Only incomes in the group currency can be allocated (the backend refuses the others).
const incomes = computed(() => (transactionStore.transactions ?? []).filter(
    tx => tx.kind === 'income' && tx.currency === props.group?.currency,
))

const groupedIncomes = computed(() => {
  const groups = new Map<string, TransactionOut[]>()

  for (const tx of incomes.value) {
    const date = tx.booked_on.toString()

    if (!groups.has(date)) groups.set(date, [])
    groups.get(date)!.push(tx)
  }

  return Array.from(groups, ([date, transactions]) => ({date, transactions}))
})

const selectedTransactionId = ref<string | null>(null)

const selectedTransaction = computed(
    () => incomes.value.find(tx => tx.public_id === selectedTransactionId.value) ?? null,
)

const selection = computed(() => selectedTransaction.value ? allocationsOf(selectedTransaction.value) : null)

const isEditing = computed(() => selection.value?.currentCents != null)

const selectTransaction = (tx: TransactionOut) => {
  const {currentCents, maxCents} = allocationsOf(tx)
  if (maxCents === 0) return

  selectedTransactionId.value = tx.public_id
  // An existing allocation is edited from its amount, a new one starts with everything still available.
  amount.value = (currentCents ?? maxCents) / 100
}


// --- ALLOCATION ---------------------------------------------------------------------- //

const amount = ref<number | null>(null)

const amountCents = computed(() => amount.value === null ? 0 : toCents(amount.value))

const exceedsMax = computed(() => !!selection.value && amountCents.value > selection.value.maxCents)

const sliderValue = computed({
  get: () => amount.value ?? 0,
  set: (value: number) => {
    amount.value = Number(value)
  },
})

// Zones of the bar, as percentages of the whole income: this group first, then each other group, locked.
const lockedZones = computed(() => {
  if (!selection.value) return []

  const {others, incomeCents, maxCents} = selection.value
  let offset = maxCents

  return others.map((allocation, index) => {
    const cents = toCents(allocation.amount)
    const zone = {
      groupPublicId: allocation.group_public_id,
      name: sharingStore.sharingGroups.find(g => g.public_id === allocation.group_public_id)?.name
          ?? 'Another group',
      cents,
      left: share(offset, incomeCents),
      width: share(cents, incomeCents),
      color: LOCKED_COLORS[index % LOCKED_COLORS.length],
    }
    offset += cents
    return zone
  })
})

const unallocatedCents = computed(() => selection.value
    ? Math.max(0, selection.value.maxCents - amountCents.value)
    : 0,
)

const isValid = computed(() => {
  if (!selection.value) return false
  if (amountCents.value <= 0 || exceedsMax.value) return false
  return amountCents.value !== selection.value.currentCents
})

const submit = () => {
  if (!isValid.value || !selectedTransactionId.value) return
  emit('save', selectedTransactionId.value, (amountCents.value / 100).toFixed(2))
  close()
}

const remove = () => {
  if (!isEditing.value || !selectedTransactionId.value) return
  emit('remove', selectedTransactionId.value)
  close()
}


// --- INFINITE SCROLL ----------------------------------------------------------------- //

const loadMoreTrigger = ref<HTMLElement | null>(null)
const scrollContainer = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | null = null

// The modal body only exists while it is open: observe the trigger whenever it is (re)rendered.
watch(loadMoreTrigger, (trigger) => {
  observer?.disconnect()
  if (!trigger) return

  observer = new IntersectionObserver((entries) => {
        if (entries[0].isIntersecting) transactionStore.fetchUserTransactions()
      },
      {
        root: scrollContainer.value,
        rootMargin: '200px',
        threshold: 0.1,
      }
  )
  observer.observe(trigger)
})

onUnmounted(() => observer?.disconnect())


// --- LIFECYCLE ----------------------------------------------------------------------- //

watch(() => props.modelValue, async (isOpen) => {
  if (!isOpen) return

  selectedTransactionId.value = null
  amount.value = null

  if (accountStore.accounts.length === 0) await accountStore.fetchUserAccounts()

  if (!selectedAccountId.value && accountStore.accounts.length > 0) {
    selectedAccountId.value = accountStore.accounts[0].public_id // the watcher loads its transactions
  } else if (selectedAccountId.value) {
    // Reload: the allocations of the incomes may have changed since the last opening.
    await transactionStore.setAccountFilter(selectedAccountId.value)
  }
}, {immediate: true})
</script>

<template>
  <BaseModal
      :model-value="modelValue"
      @update:model-value="(v) => emit('update:modelValue', v)"
      :title="`Allocate incomes to ${group?.name ?? 'unknown'}`"
      max-width="max-w-2xl"
  >
    <template v-if="group">
      <div class="flex flex-col gap-3">
        <div class="flex flex-col gap-2">
          <p class="text-sm text-zinc-500 dark:text-zinc-400">
            Choose an income, then the part of it you want to count in this group.
          </p>
          <AppSelect v-model="selectedAccountId as string"
                     :options="accountOptions"
                     placeholder="Choose account"
          />
        </div>

        <div
            ref="scrollContainer"
            class="flex-1 h-80 overflow-y-auto custom-scrollbar rounded-2xl border border-zinc-200
           dark:border-white/10 bg-white/70 dark:bg-zinc-900/70 backdrop-blur-xl shadow-xl p-3 lg:p-6">
          <template v-for="dateGroup in groupedIncomes"
                    :key="dateGroup.date">
            <!-- Date heading -->
            <div class="flex items-center gap-4 px-2 pt-4 pb-2 first:pt-0">
              <span
                  class="text-xs font-semibold uppercase tracking-wider text-zinc-400 dark:text-zinc-500 whitespace-nowrap">
                {{ formatDate(dateGroup.date) }}
              </span>
              <div class="h-px flex-1 bg-zinc-100 dark:bg-white/5"/>
            </div>

            <!-- Incomes -->
            <div class="flex flex-col">
              <div @click="selectTransaction(tx)"
                   v-for="tx in dateGroup.transactions"
                   :key="tx.public_id"
                   class="flex items-center justify-between py-3 px-6 duration-100 transition
                           border-b border-zinc-100 dark:border-white/5 last:border-0 bg-linear-to-r"
                   :class="[
                      allocationsOf(tx).maxCents === 0
                      ? 'cursor-not-allowed opacity-50'
                      : 'cursor-pointer hover:bg-[linear-gradient(to_right,transparent_0%,var(--color-emerald-50)_5%,var(--color-emerald-50)_95%,transparent_100%)] dark:hover:bg-[linear-gradient(to_right,transparent_0%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_5%,color-mix(in_oklab,var(--color-emerald-900)_20%,transparent)_95%,transparent_100%)]',
                      selectedTransactionId === tx.public_id ? 'bg-emerald-200 dark:bg-emerald-800/30 rounded-xl' : ''
                    ]">
                <div class="flex items-center gap-3 min-w-0">
                  <LucideDynamicIcon v-if="tx.category?.icon?.src"
                                     :name="tx.category.icon.src"
                                     :size="24"
                                     class-name="text-emerald-500"
                  />
                  <Wallet v-else :size="24" class="shrink-0 text-emerald-500"/>

                  <div class="flex flex-col min-w-0">
                    <span class="truncate text-sm text-zinc-900 dark:text-white">{{ tx.label }}</span>

                    <span v-if="allocationsOf(tx).maxCents === 0" class="text-xs text-zinc-500">
                      Fully allocated to other groups
                    </span>
                    <span v-else-if="tx.sharing_income_allocations.length" class="text-xs text-zinc-500">
                      {{ money(allocationsOf(tx).incomeCents - allocationsOf(tx).othersCents - (allocationsOf(tx).currentCents ?? 0)) }}
                      unallocated
                    </span>
                    <span v-else-if="tx.category" class="text-xs text-zinc-500">
                      {{ tx.category.name }}
                    </span>
                  </div>

                  <span v-if="allocationsOf(tx).currentCents !== null"
                        class="shrink-0 rounded-full bg-emerald-100 px-2 py-0.5 text-[12px] font-medium text-emerald-700
                               dark:bg-emerald-500/15 dark:text-emerald-300">
                    {{ money(allocationsOf(tx).currentCents!) }} in this group
                  </span>
                </div>

                <span class="shrink-0 font-mono text-sm tabular-nums text-emerald-500 dark:text-emerald-400">
                  +{{ money(allocationsOf(tx).incomeCents) }}
                </span>
              </div>
            </div>
          </template>

          <div v-if="transactionStore.isLoadingTransactions && !incomes.length"
               class="flex items-center justify-center gap-2 py-8 text-sm text-zinc-500">
            <LoaderCircle class="animate-spin"/>
            Loading incomes...
          </div>

          <p v-else-if="groupedIncomes.length === 0"
             class="text-sm text-zinc-500 dark:text-zinc-400 text-center py-8">
            No income in {{ group.currency }} in this account.
          </p>

          <div ref="loadMoreTrigger" class="h-1" aria-hidden="true"/>
        </div>

        <!-- Allocation of the selected income -->
        <div v-if="selectedTransaction && selection"
             class="flex flex-col gap-4 rounded-2xl border border-zinc-200 dark:border-white/10
                    bg-white/70 dark:bg-zinc-900/70 p-4">
          <div class="flex items-center justify-between gap-3">
            <div class="min-w-0">
              <p class="truncate text-sm font-medium text-zinc-900 dark:text-white">
                {{ selectedTransaction.label }}
              </p>
              <p class="text-xs text-zinc-500 dark:text-zinc-400">
                Up to {{ money(selection.maxCents) }} of {{ money(selection.incomeCents) }}
              </p>
            </div>

            <div class="flex items-center gap-2">
              <button type="button"
                      @click="amount = selection.maxCents / 100"
                      class="text-xs px-2.5 py-1 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition">
                Max
              </button>
              <MoneyInput v-model="amount"
                          :currency="group.currency"
                          :min="0"
                          :max="selection.maxCents / 100"
                          :error="exceedsMax"
                          width="8rem"/>
            </div>
          </div>

          <!-- Slider: the left part is this group's, the zones of the other groups are locked on the right -->
          <div class="relative h-6">
            <div class="absolute inset-x-0 top-1/2 h-3 -translate-y-1/2 overflow-hidden rounded-full
                        bg-zinc-100 dark:bg-white/5">
              <div class="absolute inset-y-0 left-0 bg-emerald-500 transition-[width] duration-75"
                   :style="{width: `${share(Math.min(amountCents, selection.maxCents), selection.incomeCents)}%`}"/>
              <div v-for="zone in lockedZones"
                   :key="zone.groupPublicId"
                   class="locked-zone absolute inset-y-0 cursor-not-allowed"
                   :class="zone.color"
                   :style="{left: `${zone.left}%`, width: `${zone.width}%`}"
                   :title="`${zone.name}: ${money(zone.cents)}`"/>
            </div>

            <input v-if="selection.maxCents > 0"
                   v-model.number="sliderValue"
                   type="range"
                   min="0"
                   :max="selection.maxCents / 100"
                   step="0.01"
                   class="allocation-slider absolute inset-y-0 left-0 h-6 cursor-pointer appearance-none bg-transparent"
                   :style="{width: `${share(selection.maxCents, selection.incomeCents)}%`}"/>
          </div>

          <!-- Legend -->
          <div class="flex flex-wrap gap-x-4 gap-y-2 text-xs text-zinc-500 dark:text-zinc-400">
            <span class="flex items-center gap-1.5">
              <span class="h-2.5 w-2.5 rounded-full bg-emerald-500"/>
              {{ group.name }} · {{ money(amountCents) }} ({{ percent(amountCents, selection.incomeCents) }}%)
            </span>
            <span v-for="zone in lockedZones" :key="zone.groupPublicId" class="flex items-center gap-1.5">
              <span class="h-2.5 w-2.5 rounded-full" :class="zone.color"/>
              {{ zone.name }} · {{ money(zone.cents) }} ({{ percent(zone.cents, selection.incomeCents) }}%)
            </span>
            <span class="flex items-center gap-1.5">
              <span class="h-2.5 w-2.5 rounded-full bg-zinc-200 dark:bg-white/10"/>
              Unallocated · {{ money(unallocatedCents) }}
            </span>
          </div>

          <p v-if="exceedsMax" class="text-xs text-rose-400">
            Only {{ money(selection.maxCents) }} of this income is still available.
          </p>
        </div>
      </div>
    </template>
    <div v-else>
      <p class="text-sm text-zinc-500 dark:text-zinc-400 text-center py-8">
        Cannot find sharing group.
      </p>
    </div>
    <template #footer>
      <div class="flex items-center justify-between gap-3">
        <div>
          <button v-if="isEditing"
                  type="button"
                  @click="remove"
                  class="text-sm px-4 py-2 rounded-full text-rose-500 hover:bg-rose-50 dark:hover:bg-rose-500/10 transition">
            Remove from group
          </button>
        </div>
        <div class="flex items-center gap-2">
          <button
              type="button"
              @click="close"
              class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition"
          >
            Cancel
          </button>
          <button
              type="button"
              :disabled="!isValid"
              @click="submit"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                   disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition"
          >
            {{ isEditing ? 'Update allocation' : 'Allocate' }}
          </button>
        </div>
      </div>
    </template>
  </BaseModal>
</template>

<style scoped>
.locked-zone {
  opacity: 0.7;
  background-image: repeating-linear-gradient(
      45deg,
      rgb(255 255 255 / 0.35) 0 4px,
      transparent 4px 8px
  );
}

.allocation-slider::-webkit-slider-runnable-track {
  background: transparent;
}

.allocation-slider::-moz-range-track {
  background: transparent;
}

.allocation-slider::-webkit-slider-thumb {
  appearance: none;
  height: 1.25rem;
  width: 1.25rem;
  border-radius: 9999px;
  background: white;
  border: 2px solid var(--color-emerald-500);
  box-shadow: 0 1px 3px rgb(0 0 0 / 0.25);
}

.allocation-slider::-moz-range-thumb {
  height: 1rem;
  width: 1rem;
  border-radius: 9999px;
  background: white;
  border: 2px solid var(--color-emerald-500);
  box-shadow: 0 1px 3px rgb(0 0 0 / 0.25);
}
</style>
