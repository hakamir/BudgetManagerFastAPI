import api from './axios';
import type {AxiosResponse} from "axios";

export type SharingSplitMode = 'equal' | 'income_prorata' | 'manual';
export type SharingMemberStatus = 'invited' | 'active' | 'left';
export type SharingTermsStatus = 'pending' | 'accepted' | 'rejected' | 'cancelled';
export type SharingPeriodStatus = 'open' | 'closed';
export type InvitationResponse = 'accept' | 'decline';
export type SharingSettlementStatus = 'requested' | 'awaiting_confirmation' | 'confirmed' | 'cancelled';
export type SharingClosureStatus = 'pending' | 'suspended' | 'completed' | 'cancelled';
export type SharingRemainderPolicy = 'carry' | 'waive';
export type SharingZeroIncomePolicy = 'reimburse' | 'exclude';

export interface SharingMemberOut {
  user_public_id: string
  first_name: string | null
  last_name: string | null
  avatar_url: string | null
  status: SharingMemberStatus
  joined_at: string | null  // null while invited
  left_at: string | null
  is_me: boolean
}

export interface SharingTermsShareWrite {
  user_public_id: string
  weight: string | null
}

export interface SharingTermsShareOut {
  user_public_id: string
  weight: string | null
}

export interface SharingTermsVoteOut {
  user_public_id: string
  approved: boolean
  voted_at: string
}

export interface SharingBalanceOut {
  user_public_id: string
  paid_amount: string
  due_amount: string
  carried_in_amount: string
  settled_amount: string
  net_amount: string // paid - due + carried_in
}

export interface SharingTermsOut {
  public_id: string
  status: SharingTermsStatus
  split_mode: SharingSplitMode
  zero_income_policy: SharingZeroIncomePolicy
  effective_from: string
  proposed_by_public_id: string
  created_at: string
  decided_at: string | null
  shares: SharingTermsShareOut[]
  votes: SharingTermsVoteOut[]
}

export interface SharingPeriodOut {
  public_id: string
  status: SharingPeriodStatus
  starts_on: string
  ends_on: string
  closed_at: string | null
  settled_at: string | null
  balances: SharingBalanceOut[]  // snapshot if closed, computed live if open
  prorata_unavailable: boolean // income prorata rules without any income: balances show an equal split
}

export interface SharingGroupOut {
  public_id: string
  name: string
  currency: string
  created_by_public_id: string | null
  created_at: string
  updated_at: string
  archived_at: string | null
  members: SharingMemberOut[]
  current_terms: SharingTermsOut | null
  pending_terms: SharingTermsOut | null
  upcoming_terms: SharingTermsOut | null
  current_period_public_id: string | null
  periods: SharingPeriodOut[]
}

export interface SharingPeriodsWrite {
  count: number // Greater than one only
}

export interface SharingGroupWrite {
  name: string
  currency: string
}

export interface SharingInviteWrite {
  email: string
}

export interface SharingInvitationOut {
  status: SharingMemberStatus
  joined_at: string | null
  left_at: string | null
}

export interface SharingInvitationWrite {
  response: InvitationResponse
}

export interface SharingTermsWrite {
  target_period_public_id: string
  split_mode: SharingSplitMode
  zero_income_policy: SharingZeroIncomePolicy | null
  shares: SharingTermsShareWrite[]
}

export interface SharingTermsVoteWrite {
  approved: boolean
}

export interface SharingIncomeAllocationWrite {
  amount: string
}

export interface SharingIncomeAllocationOut {
  transaction_public_id: string
  user_public_id: string // the member whose income it is
  label: string
  booked_on: string
  income_amount: string
  amount: string
  created_at: string
}

export interface SharingIncomeAllocationsOut {
  total: number
  limit: number
  offset: number
  items: SharingIncomeAllocationOut[]
}

export interface SharingTransactionsWrite {
  transaction_public_ids: string[]
}

export interface SharingTransactionsChangedOut {
  transaction_public_ids: string[] // Transaction whose link actually changed
}

export interface SharingTransferWrite {
  to_user_public_id: string
  from_account_public_id: string
  amount: number
  transferred_on: string // Date of transfer
}

export interface SharingTransferAcceptWrite {
  to_account_public_id: string
}

export interface SharingClosureWrite {
  period_public_ids: string[]
  remainder_policy: SharingRemainderPolicy
  transfers: SharingTransferWrite[]
}

export interface SharingClosureConfirmationOut {
  user_public_id: string
  confirmed_at: string
}

export interface SharingClosureResidualOut {
  user_public_id: string
  amount: string
}

export interface SharingSuggestedTransferOut {
  from_user_public_id: string
  to_user_public_id: string
  amount: string
}

export interface SharingTransferOut {
  public_id: string
  status: SharingSettlementStatus
  from_user_public_id: string
  to_user_public_id: string
  amount: string
  suggested_amount: string
  transferred_on: string // date on the member's bank accounts
  from_account: string | null
  to_account: string | null
  transaction_public_id: string | null
  created_at: string // datetime
  confirmed_at: string | null // datetime
}

export interface SharingClosureOut {
  public_id: string
  status: SharingClosureStatus
  remainder_policy: SharingRemainderPolicy
  created_by_public_id: string
  created_at: string
  decided_at: string | null
  period_public_ids: string[]
  confirmations: SharingClosureConfirmationOut[]
  residuals: SharingClosureResidualOut[]
  suggested_transfers: SharingSuggestedTransferOut[]
  transfers: SharingTransferOut[]
  unsettled_departure_user_public_ids: string[]
}

// List user sharing group
export const userSharingGroupsListRequest = (): Promise<AxiosResponse<SharingGroupOut[]>> => {
  return api.get<SharingGroupOut[]>('/api/sharing/groups')
}

// Get user sharing group
export const userSharingGroupRequest = (publicId: string): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.get<SharingGroupOut>(`/api/sharing/groups/${publicId}`)
}

// Create user sharing group
export const userSharingGroupCreateRequest = (payload: SharingGroupWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>('/api/sharing/groups', payload)
}

// Delete user sharing group
export const userSharingGroupDeleteRequest = (publicId: string): Promise<AxiosResponse<void>> => {
  return api.delete<void>(`/api/sharing/groups/${publicId}`)
}

// Invite user sharing member
export const userSharingGroupInviteRequest = (publicId: string, payload: SharingInviteWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/members`, payload)
}

// Respond to user sharing invitation
export const userSharingGroupRespondInvitationRequest = (publicId: string, payload: SharingInvitationWrite): Promise<AxiosResponse<SharingInvitationOut>> => {
  return api.patch<SharingInvitationOut>(`/api/sharing/groups/${publicId}/members/me`, payload)
}

// Propose user sharing terms
export const userSharingGroupProposeTermsRequest = (publicId: string, payload: SharingTermsWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/terms`, payload)
}

// Vote user sharing terms
export const userSharingGroupVoteTermsRequest = (publicId: string, termsPublicId: string, payload: SharingTermsVoteWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/terms/${termsPublicId}/votes`, payload)
}

// List user income allocations
export interface SharingIncomeAllocationsRequestParams {
  limit?: number
  offset?: number
  periodPublicId?: string
}

export const userSharingGroupListIncomeAllocationsRequest = (
  publicId: string,
  {limit, offset, periodPublicId}: SharingIncomeAllocationsRequestParams = {},
): Promise<AxiosResponse<SharingIncomeAllocationsOut>> => {
  return api.get<SharingIncomeAllocationsOut>(`/api/sharing/groups/${publicId}/income-allocations`, {
    params: {
      limit,
      offset,
      period_public_id: periodPublicId,
    },
  })
}

// Put user income allocation
export const userSharingGroupPutIncomeAllocationRequest = (publicId: string, transactionPublicId: string, payload: SharingIncomeAllocationWrite): Promise<AxiosResponse<SharingIncomeAllocationOut>> => {
  return api.put<SharingIncomeAllocationOut>(`/api/sharing/groups/${publicId}/income-allocations/${transactionPublicId}`, payload)
}

// Remove user income allocation
export const userSharingGroupRemoveIncomeAllocationRequest = (publicId: string, transactionPublicId: string): Promise<AxiosResponse<void>> => {
  return api.delete<void>(`/api/sharing/groups/${publicId}/income-allocations/${transactionPublicId}`)
}

// Link user transactions
export const userSharingGroupLinkTransactionsRequest = (publicId: string, payload: SharingTransactionsWrite): Promise<AxiosResponse<SharingTransactionsChangedOut>> => {
  return api.post<SharingTransactionsChangedOut>(`/api/sharing/groups/${publicId}/transactions`, payload)
}

// Unlink user transactions
export const userSharingGroupUnlinkTransactionsRequest = (publicId: string, payload: SharingTransactionsWrite): Promise<AxiosResponse<SharingTransactionsChangedOut>> => {
  return api.post<SharingTransactionsChangedOut>(`/api/sharing/groups/${publicId}/transactions/unlink`, payload)
}

// Create user future periods
export const userSharingGroupCreateFuturePeriodsRequest = (publicId: string, payload: SharingPeriodsWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/periods`, payload)
}

// Delete user future periods
export const userSharingGroupDeleteFuturePeriodsRequest = (publicId: string, periodPublicId: string): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.delete<SharingGroupOut>(`/api/sharing/groups/${publicId}/periods/${periodPublicId}`)
}

// Create user closure
export const userSharingGroupCreateClosureRequest = (publicId: string, payload: SharingClosureWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/closures`, payload)
}

// List user closures
export const userSharingGroupListClosuresRequest = (publicId: string): Promise<AxiosResponse<SharingClosureOut[]>> => {
  return api.get<SharingClosureOut[]>(`/api/sharing/groups/${publicId}/closures`)
}

// Confirm user closure
export const userSharingGroupConfirmClosureRequest = (publicId: string, closurePublicId: string): Promise<AxiosResponse<SharingGroupOut | void>> => {
  return api.post<SharingGroupOut | void>(`/api/sharing/groups/${publicId}/closures/${closurePublicId}/confirmations`)
}

// Cancel user closure
export const userSharingGroupCancelClosureRequest = (publicId: string, closurePublicId: string): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.delete<SharingGroupOut>(`/api/sharing/groups/${publicId}/closures/${closurePublicId}`)
}

// Declare user transfer
export const userSharingGroupDeclareTransferRequest = (publicId: string, closurePublicId: string, payload: SharingTransferWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/closures/${closurePublicId}/transfers`, payload)
}

// Accept user transfer
export const userSharingGroupAcceptTransferRequest = (publicId: string, closurePublicId: string, transferPublicId: string, payload: SharingTransferAcceptWrite): Promise<AxiosResponse<SharingGroupOut | void>> => {
  return api.post<SharingGroupOut | void>(`/api/sharing/groups/${publicId}/closures/${closurePublicId}/transfers/${transferPublicId}/accept`, payload)
}

// Withdraw user transfer
export const userSharingGroupWithdrawTransferRequest = (publicId: string, closurePublicId: string, transferPublicId: string): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.delete<SharingGroupOut>(`/api/sharing/groups/${publicId}/closures/${closurePublicId}/transfers/${transferPublicId}`)
}

// Resume user closure
export const userSharingGroupResumeClosureRequest = (publicId: string, closurePublicId: string): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/closures/${closurePublicId}/resume`)
}

// Request leave
export const userSharingGroupRequestLeaveRequest = (publicId: string): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/leave`)
}

// Cancel leave
export const userSharingGroupCancelLeaveRequest = (publicId: string): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.delete<SharingGroupOut>(`/api/sharing/groups/${publicId}/leave`)
}