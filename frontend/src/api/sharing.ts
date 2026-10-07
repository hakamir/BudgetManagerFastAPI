import api from './axios';
import type {AxiosResponse} from "axios";


export type SharingMemberStatus = 'invited' | 'active' | 'left';
export type SharingTermsStatus = 'pending' | 'accepted' | 'rejected' | 'cancelled';
export type SharingSplitMode = 'equal' | 'income_prorata' | 'manual';
// Closed: due, fix balances, waiting for settlement; Settled: all settlement confirmed
export type SharingPeriodStatus = 'open' | 'closed' | 'settled';
export type InvitationResponse = 'accept' | 'decline';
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
  current_period: SharingPeriodOut | null
  open_periods: SharingPeriodOut[] // Unclosed periods, oldest first
}

export interface SharingPeriodsWrite {
  count: number // Greater than one only
}

export interface SharingPeriodSyncOut {
  created: number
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
  label: string
  booked_on: string
  income_amount: string
  amount: string
  created_at: string
}

export interface SharingTransactionsWrite {
  transaction_public_ids: string[]
}

export interface SharingTransactionsChangedOut {
  transaction_public_ids: string[] // Transaction whose link actually changed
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
  return api.patch<SharingGroupOut>(`/api/sharing/groups/${publicId}/terms/${termsPublicId}/votes`, payload)
}

// List user income allocations
export const userSharingGroupListIncomeAllocationsRequest = (publicId: string): Promise<AxiosResponse<SharingIncomeAllocationOut[]>> => {
  return api.get<SharingIncomeAllocationOut[]>(`/api/sharing/groups/${publicId}/income-allocations`)
}

// Put user income allocations
export const userSharingGroupPutIncomeAllocationsRequest = (publicId: string, transactionPublicId: string, payload: SharingIncomeAllocationWrite): Promise<AxiosResponse<SharingIncomeAllocationOut>> => {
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
