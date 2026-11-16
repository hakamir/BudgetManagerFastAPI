import {defineStore} from "pinia";
import {ref} from "vue";
import {
  type SharingClosureOut,
  type SharingClosureWrite,
  type SharingGroupOut,
  type SharingGroupWrite, type SharingIncomeAllocationOut,
  type SharingIncomeAllocationWrite,
  type SharingInvitationWrite,
  type SharingInviteWrite,
  type SharingPeriodOut,
  type SharingTermsVoteWrite,
  type SharingTermsWrite,
  type SharingTransferAcceptWrite, type SharingTransferWrite, userSharingGroupAcceptTransferRequest,
  userSharingGroupCancelClosureRequest,
  userSharingGroupCancelLeaveRequest, userSharingGroupConfirmClosureRequest, userSharingGroupCreateClosureRequest,
  userSharingGroupCreateFuturePeriodsRequest,
  userSharingGroupCreateRequest, userSharingGroupDeclareTransferRequest,
  userSharingGroupDeleteFuturePeriodsRequest,
  userSharingGroupDeleteRequest,
  userSharingGroupInviteRequest,
  userSharingGroupLinkTransactionsRequest, userSharingGroupListClosuresRequest,
  userSharingGroupListIncomeAllocationsRequest,
  userSharingGroupProposeTermsRequest,
  userSharingGroupPutIncomeAllocationRequest, userSharingGroupRemoveIncomeAllocationRequest,
  userSharingGroupRequest, userSharingGroupRequestLeaveRequest,
  userSharingGroupRespondInvitationRequest, userSharingGroupResumeClosureRequest,
  userSharingGroupsListRequest,
  userSharingGroupUnlinkTransactionsRequest,
  userSharingGroupVoteTermsRequest, userSharingGroupWithdrawTransferRequest
} from "@api/sharing.ts";
import {type TransactionOut, userTransactionRequest} from "@api/transaction.ts";
import {getLocale} from "@utils/locale.ts";

export interface PeriodModel {
  limit: number
  offset: number
  total: number
  loading: boolean
  loaded: boolean
  error: string
}

export interface PeriodTransactions extends PeriodModel {
  items: TransactionOut[]
}

export interface PeriodAllocations extends PeriodModel {
  items: SharingIncomeAllocationOut[]
}

export const useSharingStore = defineStore("sharing", () => {
  const sharingGroups = ref<SharingGroupOut[]>([]);
  const periodTransactions = ref<Record<string, PeriodTransactions>>({});
  const periodAllocations = ref<Record<string, PeriodAllocations>>({});
  const closures = ref<Record<string, SharingClosureOut>>({});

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

  const fetchSharingGroup = async (groupPublicId: string) => {
    loading.value = true
    try {
      const res = await userSharingGroupRequest(groupPublicId);
      sharingGroups.value = [res.data];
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
    await fetchSharingGroups()
  }

  const isInvited = (group: SharingGroupOut) => {
    return group.members.some(member => member.is_me && member.status === 'invited')
  }

  const respondToInvitation = async (groupPublicId: string, payload: SharingInvitationWrite) => {
    await userSharingGroupRespondInvitationRequest(groupPublicId, payload)
    await fetchSharingGroups()
  }

  const proposeSharingTerms = async (groupPublicId: string, payload: SharingTermsWrite) => {
    await userSharingGroupProposeTermsRequest(groupPublicId, payload)
  }

  const voteSharingTerms = async (groupPublicId: string, termsPublicId: string, payload: SharingTermsVoteWrite) => {
    await userSharingGroupVoteTermsRequest(groupPublicId, termsPublicId, payload)
  }

  const listIncomeAllocations = async (
    groupPublicId: string,
    period: SharingPeriodOut,
    limit: number = 15,
    reset: boolean = false) => {
    if (reset) {
      periodAllocations.value[period.public_id] = {
        items: [],
        limit,
        offset: 0,
        total: 0,
        loading: false,
        loaded: false,
        error: ''
      }
    }

    const state = periodAllocations.value[period.public_id]

    if (state.loading || (state.loaded && state.offset >= state.total)) return

    state.loading = true

    try {
      const res = await userSharingGroupListIncomeAllocationsRequest(groupPublicId, {
        limit: state.limit,
        offset: state.offset,
        periodPublicId: period.public_id,
      })
      const items = [...state.items, ...res.data.items]
      periodAllocations.value[period.public_id] = {
        ...state,
        items,
        offset: state.offset + res.data.items.length,
        total: res.data.total,
        loading: false,
        loaded: true,
        error: ''
      }

    } catch (error) {
      delete periodAllocations.value[period.public_id]
      throw error
    }
  }

  const updateIncomeAllocation = async (groupPublicId: string, transactionPublicId: string, payload: SharingIncomeAllocationWrite) => {
    await userSharingGroupPutIncomeAllocationRequest(groupPublicId, transactionPublicId, payload)
  }

  const removeIncomeAllocation = async (groupPublicId: string, transactionPublicId: string) => {
    await userSharingGroupRemoveIncomeAllocationRequest(groupPublicId, transactionPublicId)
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

  const createClosure = async (groupPublicId: string, payload: SharingClosureWrite) => {
    await userSharingGroupCreateClosureRequest(groupPublicId, payload)
  }

  const fetchClosures = async (groupPublicId: string) => {
    const res = await userSharingGroupListClosuresRequest(groupPublicId);

    closures.value = Object.fromEntries(
      res.data.flatMap((closure) =>
        closure.period_public_ids.map((periodPublicId) => [
          periodPublicId,
          closure,
        ]),
      ),
    );
  };

  const confirmClosure = async (groupPublicId: string, closurePublicId: string) => {
    await userSharingGroupConfirmClosureRequest(groupPublicId, closurePublicId);
  }

  const cancelClosure = async (groupPublicId: string, closurePublicId: string) => {
    await userSharingGroupCancelClosureRequest(groupPublicId, closurePublicId);
  }

  const declareTransfer = async (groupPublicId: string, closurePublicId: string, payload: SharingTransferWrite) => {
    await userSharingGroupDeclareTransferRequest(groupPublicId, closurePublicId, payload);
  }

  const acceptTransfer = async (groupPublicId: string, closurePublicId: string, transferPublicId: string, payload: SharingTransferAcceptWrite) => {
    await userSharingGroupAcceptTransferRequest(groupPublicId, closurePublicId, transferPublicId, payload);
  }

  const withdrawTransfer = async (groupPublicId: string, closurePublicId: string, transferPublicId: string) => {
    await userSharingGroupWithdrawTransferRequest(groupPublicId, closurePublicId, transferPublicId);
  }

  const resumeClosure = async (groupPublicId: string, closurePublicId: string) => {
    await userSharingGroupResumeClosureRequest(groupPublicId, closurePublicId);
  }

  const requestLeaveGroup = async (groupPublicId: string) => {
    await userSharingGroupRequestLeaveRequest(groupPublicId);
  }

  const cancelLeaveGroup = async (groupPublicId: string) => {
    await userSharingGroupCancelLeaveRequest(groupPublicId);
  }

  return {
    sharingGroups,
    periodTransactions,
    periodAllocations,
    closures,
    isOwner,

    // Groups
    fetchSharingGroups,
    fetchSharingGroup,
    createSharingGroups,
    deleteSharingGroup,

    // Invitation
    inviteNewMemberToGroup,
    respondToInvitation,
    isInvited,

    // Terms
    proposeSharingTerms,
    voteSharingTerms,

    // Income allocations
    removeIncomeAllocation,
    updateIncomeAllocation,
    listIncomeAllocations,

    // Transactions (expenses)
    fetchCurrentPeriodTransactions,
    fetchTransactionsFromPeriod,
    getPeriodTransactions,
    isPeriodTransactionLoading,
    hasPeriodTransactions,
    linkTransactions,
    unlinkTransactions,
    linkedTransactions,

    // Periods
    getCurrentPeriod,
    addNewPeriod,
    deletePeriod,

    // Closures
    createClosure,
    fetchClosures,
    confirmClosure,
    cancelClosure,
    declareTransfer,
    acceptTransfer,
    withdrawTransfer,
    resumeClosure,

    // Leave group
    requestLeaveGroup,
    cancelLeaveGroup,
  };
});
