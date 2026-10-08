import {defineStore} from "pinia";
import {ref} from "vue";
import {
  type SharingGroupOut,
  type SharingGroupWrite, type SharingInviteWrite, type SharingPeriodOut,
  userSharingGroupCreateRequest, userSharingGroupDeleteRequest, userSharingGroupInviteRequest,
  userSharingGroupsListRequest
} from "@api/sharing.ts";
import {type TransactionOut, userTransactionRequest} from "@api/transaction.ts";
import {getLocale} from "@utils/locale.ts";

export default interface PeriodTransactions {
  items: TransactionOut[]
  total: number
  loading: boolean
  loaded: boolean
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

  const fetchTransactionsFromPeriod = async (sharingGroupPublicId: string, period: SharingPeriodOut) => {
    const existing = periodTransactions.value[period.public_id]

    if (existing?.loaded || existing?.loading) return

    periodTransactions.value[period.public_id] = {
      items: [],
      total: 0,
      loading: true,
      loaded: false
    }

    try {
      const res = await userTransactionRequest({
        limit: 10,
        offset: 0,
        locale: getLocale(),
        bookedFrom: period.starts_on,
        bookedTo: period.ends_on,
        sharingGroupPublicId: sharingGroupPublicId,
      })

      periodTransactions.value[period.public_id] = {
        items: res.data.items,
        total: res.data.total,
        loading: false,
        loaded: true
      }

    } catch (error) {
      delete periodTransactions.value[period.public_id]
      throw error
    }
  }

  const fetchCurrentPeriodTransactions = async () => {
    const req = sharingGroups.value
      .filter(group => group.current_period !== null)
      .map(group => fetchTransactionsFromPeriod(
        group.public_id,
        group.current_period!,
      ))
    await Promise.all(req)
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
    isPeriodTransactionLoading,
    hasPeriodTransactions,
    getPeriodTransactions,
  };
});
