<script setup lang="ts">
import type {RecurringTransactionView} from '@stores/recurring.ts'
import type {CategoryGroupsWithCategoriesByTransactionType} from '@api/category.ts'
import CategoryPicker from '@components/CategoryPicker.vue'
import AppSelect from '@components/AppSelect.vue'
import type {SelectOption} from '@components/AppSelect.vue'
import DayCalendar from '@components/calendar/DayCalendar.vue'
import {useRecurringRuleForm} from '@composables/recurring/useRecurringRuleForm.ts'
import {useRecurringAccounts} from '@composables/recurring/useRecurringAccounts.ts'
import {computed} from 'vue'

const props = defineProps<{
  recurring: RecurringTransactionView
  categories: CategoryGroupsWithCategoriesByTransactionType
  isSaving: boolean
}>()

const emit = defineEmits<{ cancel: [], save: [payload: any] }>()

const {accountOptions} = useRecurringAccounts()

const rule = useRecurringRuleForm(() => props.recurring, () => props.categories)

const toAccountOptions = computed(() =>
    accountOptions.value.filter((o) => o.value !== rule.form.value.from_account_public_id),
)

const intervalUnitOptions: SelectOption[] = [
  {value: 'day', label: 'Day(s)'},
  {value: 'week', label: 'Week(s)'},
  {value: 'month', label: 'Month(s)'},
  {value: 'year', label: 'Year(s)'},
]

const submit = () => {
  if (!rule.isValid.value) return
  emit('save', rule.buildPayload())
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex items-center gap-2 flex-wrap">
      <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
        <button type="button"
                @click="rule.selectedTransactionType.value = 'expense/income'; rule.entryType.value = 'expense'"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="rule.selectedTransactionType.value === 'expense/income'
                  ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm' : 'text-zinc-500 dark:text-zinc-400'">
          Expense/income
        </button>
        <button type="button" @click="rule.selectedTransactionType.value = 'transfer'"
                class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                :class="rule.selectedTransactionType.value === 'transfer'
                  ? 'bg-white dark:bg-zinc-800 text-zinc-900 dark:text-white shadow-sm' : 'text-zinc-500 dark:text-zinc-400'">
          Transfer
        </button>
      </div>
    </div>

    <template v-if="rule.selectedTransactionType.value === 'expense/income'">
      <div class="flex items-center gap-2 flex-wrap">
        <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
          <button type="button" @click="rule.setEntryType('expense')"
                  class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                  :class="rule.entryType.value === 'expense'
                    ? 'bg-white dark:bg-zinc-800 text-orange-600 dark:text-orange-400 shadow-sm' : 'text-zinc-500 dark:text-zinc-400'">
            Dépense
          </button>
          <button type="button" @click="rule.setEntryType('income')"
                  class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                  :class="rule.entryType.value === 'income'
                    ? 'bg-white dark:bg-zinc-800 text-emerald-600 dark:text-emerald-400 shadow-sm' : 'text-zinc-500 dark:text-zinc-400'">
            Revenu
          </button>
        </div>
        <CategoryPicker v-model="rule.form.value.category_public_id" :groups="rule.groupsFor.value"
                        :accent="rule.entryType.value" placeholder="Choose the category"/>
        <AppSelect v-model="rule.form.value.account_public_id as string" :options="accountOptions"
                   placeholder="Choose account"/>
      </div>
    </template>

    <template v-else>
      <div class="flex items-center gap-2">
        <AppSelect v-model="rule.form.value.from_account_public_id as string" :options="accountOptions"
                   placeholder="From account" class="flex-1 min-w-0"/>
        <AppSelect v-model="rule.form.value.to_account_public_id as string" :options="toAccountOptions"
                   placeholder="To account" class="flex-1 min-w-0"/>
      </div>
    </template>

    <input v-model="rule.form.value.label" type="text" placeholder="Label"
           class="rounded-lg border border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white placeholder:text-zinc-400"/>
    <input v-model="rule.form.value.description" type="text" placeholder="Description"
           class="rounded-lg border border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 px-2.5 py-1.5 text-sm text-zinc-900 dark:text-white placeholder:text-zinc-400"/>

    <div
        class="flex flex-col gap-3 p-3 rounded-xl border border-zinc-100 dark:border-white/5 bg-zinc-50/50 dark:bg-white/2">
      <div class="flex items-center gap-2 flex-wrap">
        <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400">Every</span>
        <input v-model.number="rule.form.value.interval_count" type="number" min="1"
               class="w-16 rounded-lg border border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 px-2 py-1.5 text-sm text-center"/>
        <AppSelect v-model="rule.form.value.interval_unit as string" :options="intervalUnitOptions" class="w-36"/>
        <label v-if="rule.form.value.interval_unit === 'month'"
               class="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400 ml-2 cursor-pointer">
          <input type="checkbox" v-model="rule.form.value.anchor_to_month_end"/>
          Anchor to end of month
        </label>
      </div>

      <div class="flex items-center gap-2">
        <span class="text-xs font-medium text-zinc-500 dark:text-zinc-400">Ends</span>
        <div class="flex items-center gap-2 flex-wrap">
          <div class="inline-flex rounded-full bg-zinc-100 dark:bg-white/5 p-0.5 shrink-0">
            <button type="button" @click="rule.endCondition.value = 'never'"
                    class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                    :class="rule.endCondition.value === 'never' ? 'bg-white dark:bg-zinc-800 shadow-sm' : 'text-zinc-500'">
              Never
            </button>
            <button type="button" @click="rule.endCondition.value = 'date'"
                    class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                    :class="rule.endCondition.value === 'date' ? 'bg-white dark:bg-zinc-800 shadow-sm' : 'text-zinc-500'">
              On date
            </button>
            <button type="button" @click="rule.endCondition.value = 'occurrences'"
                    class="px-2.5 py-1 rounded-full text-[11px] font-medium transition"
                    :class="rule.endCondition.value === 'occurrences' ? 'bg-white dark:bg-zinc-800 shadow-sm' : 'text-zinc-500'">
              After N times
            </button>
          </div>
          <DayCalendar v-if="rule.endCondition.value === 'date'" v-model:booked-from="rule.endDate.value"
                       v-model:booked-to="rule.endDate.value" width="7rem"/>
          <input v-if="rule.endCondition.value === 'occurrences'" v-model.number="rule.maxOccurrences.value"
                 type="number" min="1" placeholder="Occurrences"
                 class="w-28 rounded-lg border border-zinc-200 dark:border-white/10 bg-white dark:bg-white/5 px-2 py-1.5 text-sm"/>
        </div>
      </div>

      <label class="flex items-center gap-1.5 text-xs text-zinc-500 dark:text-zinc-400 cursor-pointer">
        <input type="checkbox" v-model="rule.form.value.generate_previous_transactions"/>
        Generate occurrences already due since the effective date
      </label>
    </div>

    <div class="flex items-center justify-end gap-2">
      <button type="button" @click="emit('cancel')"
              class="text-sm px-4 py-2 rounded-full text-zinc-500 hover:bg-zinc-100 dark:hover:bg-white/5 transition">
        Annuler
      </button>
      <button type="button" :disabled="!rule.isValid.value || isSaving" @click="submit"
              class="text-sm font-medium px-4 py-2 rounded-full bg-zinc-900 text-white dark:bg-white dark:text-zinc-900
                     disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90 transition">
        Enregistrer
      </button>
    </div>
  </div>
</template>