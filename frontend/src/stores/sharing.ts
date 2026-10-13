import {defineStore} from "pinia";
import {ref} from "vue";
import {
  type SharingGroupOut,
  type SharingGroupWrite,
  type SharingInviteWrite,
  type SharingPeriodOut, userSharingGroupCreateFuturePeriodsRequest,
  userSharingGroupCreateRequest, userSharingGroupDeleteFuturePeriodsRequest,
  userSharingGroupDeleteRequest,
  userSharingGroupInviteRequest,
  userSharingGroupLinkTransactionsRequest,
  userSharingGroupsListRequest,
  userSharingGroupUnlinkTransactionsRequest
} from "@api/sharing.ts";
import {type TransactionOut, userTransactionRequest} from "@api/transaction.ts";
import {getLocale} from "@utils/locale.ts";

export interface PeriodTransactions {
  items: TransactionOut[]
  limit: number
  offset: number
  total: number
  loading: boolean
  loaded: boolean
  error: string
}

export const useSharingStore = defineStore("sharing", () => {
  const sharingGroups = ref<SharingGroupOut[]>([]);
  const periodTransactions = ref<Record<string, PeriodTransactions>>({});

  const loading = ref(false)

  const fetchSharingGroups = async () => {
    loading.value = true
    try {
      const res = await userSharingGroupsListRequest();
      sharingGroups.value = res.data;
    } finally {
      loading.value = false
    }
  }

  const createSharingGroups = async (payload: SharingGroupWrite) => {
    await userSharingGroupCreateRequest(payload);
    await fetchSharingGroups();
  }

  const deleteSharingGroup = async (groupPublicId: string) => {
    await userSharingGroupDeleteRequest(groupPublicId);
    await fetchSharingGroups();
  }

  const inviteNewMemberToGroup = async (groupPublicId: string, payload: SharingInviteWrite) => {
    await userSharingGroupInviteRequest(groupPublicId, payload)
  }

  const fetchTransactionsFromPeriod = async (
    sharingGroupPublicId: string,
    period: SharingPeriodOut,
    limit: number = 15,
    reset: boolean = false) => {
    if (reset) {
      periodTransactions.value[period.public_id] = {
        items: [],
        limit,
        offset: 0,
        total: 0,
        loading: false,
        loaded: false,
        error: ''
      }
    }

    const state = periodTransactions.value[period.public_id]

    if (state.loading || (state.loaded && state.offset >= state.total)) return

    state.loading = true

    try {
      const res = await userTransactionRequest({
        limit: state.limit,
        offset: state.offset,
        locale: getLocale(),
        bookedFrom: period.starts_on,
        bookedTo: period.ends_on,
        sharingGroupPublicId,
      })

      const items = [...state.items, ...res.data.items]

      periodTransactions.value[period.public_id] = {
        ...state,
        items,
        offset: state.offset + res.data.items.length,
        total: res.data.total,
        loading: false,
        loaded: true,
        error: ''
      }

    } catch (error) {
      delete periodTransactions.value[period.public_id]
      throw error
    }
  }

  const fetchCurrentPeriodTransactions = async () => {
    const req = sharingGroups.value.flatMap(group => {
      if (group.current_period_public_id === null) return []
      const period = getCurrentPeriod(group)
      if (!period) return []

      return [fetchTransactionsFromPeriod(group.public_id, period, 5, true)]
    })
    await Promise.all(req)
  }

  const getCurrentPeriod = (group: SharingGroupOut): SharingPeriodOut | undefined => {
    return group.periods
      .find(period => period.public_id === group.current_period_public_id)
  }

  const isPeriodTransactionLoading = (periodPublicId: string): boolean => {
    return periodTransactions.value[periodPublicId]?.loading ?? false
  }

  const hasPeriodTransactions = (periodPublicId: string): boolean => {
    return periodTransactions.value[periodPublicId]?.loaded ?? false
  }

  const getPeriodTransactions = (periodPublicId: string): TransactionOut[] => {
    return periodTransactions.value[periodPublicId]?.items ?? []
  }

  const isOwner = (group: SharingGroupOut): boolean => {
    return group.members.some(
      (member) =>
        group.created_by_public_id === member.user_public_id && member.is_me
    )
  }

  const linkTransactions = async (groupPublicId: string, publicIds: string[]) => {
    await userSharingGroupLinkTransactionsRequest(groupPublicId, {transaction_public_ids: publicIds})
  }

  const unlinkTransactions = async (groupPublicId: string, publicIds: string[]) => {
    await userSharingGroupUnlinkTransactionsRequest(groupPublicId, {transaction_public_ids: publicIds})
  }

  const linkedTransactions = async (group: SharingGroupOut): Promise<TransactionOut[]> => {
    const res = await userTransactionRequest({
      locale: getLocale(),
      sharingGroupPublicId: group.public_id,
    });
    const transactions = res.data.items
    const me = group.members.find(member => member.is_me);

    // Only returns transactions that are linked to the group and are owned by the user
    return transactions.filter(
      transaction => transaction.paid_by_user_public_id === me?.user_public_id
    )
  }

  const addNewPeriod = async (groupPublicId: string) => {
    await userSharingGroupCreateFuturePeriodsRequest(groupPublicId, {count: 1})
  }

  const deletePeriod = async (groupPublicId: string, periodPublicId: string) => {
    await userSharingGroupDeleteFuturePeriodsRequest(groupPublicId, periodPublicId);
  }

  return {
    sharingGroups,
    periodTransactions,
    isOwner,
    fetchSharingGroups,
    createSharingGroups,
    deleteSharingGroup,
    inviteNewMemberToGroup,
    fetchTransactionsFromPeriod,
    fetchCurrentPeriodTransactions,
    getCurrentPeriod,
    isPeriodTransactionLoading,
    hasPeriodTransactions,
    getPeriodTransactions,
    linkTransactions,
    unlinkTransactions,
    linkedTransactions,
    addNewPeriod,
    deletePeriod,
  };
});
