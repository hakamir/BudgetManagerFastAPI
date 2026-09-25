import {computed} from 'vue'
import {useAccountStore} from '@stores/account.ts'
import type {SelectOption} from '@components/inputs/AppSelect.vue'

export function useRecurringAccounts() {
  const accountStore = useAccountStore()

  const accountOptions = computed<SelectOption[]>(() =>
    accountStore.accounts.map((a) => ({value: a.public_id, label: a.label})),
  )

  const accountCurrency = (accountId: string | null | undefined): string =>
    accountStore.accounts.find((a) => a.public_id === accountId)?.currency ?? 'EUR'

  const toAccountOptionsExcluding = (excludedId: string | undefined) =>
    computed(() => accountOptions.value.filter((o) => o.value !== excludedId))

  return {accountStore, accountOptions, accountCurrency, toAccountOptionsExcluding}
}