import api from './axios';
import type {AxiosResponse} from "axios";


export type SharingMemberStatus = 'invited' | 'active' | 'left';
export type SharingTermsStatus = 'pending' | 'accepted' | 'rejected' | 'cancelled';
export type SharingSplitMode = 'equal' | 'income_prorata' | 'manual';
export type SharingPeriodUnit = 'day' | 'week' | 'month';
// Closed: due, fix balances, waiting for settlement; Settled: all settlement confirmed
export type SharingPeriodStatus = 'open' | 'closed' | 'settled';
export type InvitationResponse = 'accept' | 'decline';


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
  declared_income: string | null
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
  period_unit: SharingPeriodUnit
  period_count: number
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
  split_mode: SharingSplitMode
  period_unit: SharingPeriodUnit
  period_count: number
  apply_immediately: boolean
  shares: SharingTermsShareWrite[]
}

export interface SharingTermsVoteWrite {
  approved: boolean
}


export const userSharingGroupsListRequest = (): Promise<AxiosResponse<SharingGroupOut[]>> => {
  return api.get<SharingGroupOut[]>('/api/sharing/groups')
}

export const userSharingGroupRequest = (publicId: string): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.get<SharingGroupOut>(`/api/sharing/groups/${publicId}`)
}

export const userSharingGroupCreateRequest = (payload: SharingGroupWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>('/api/sharing/groups', payload)
}

export const userSharingGroupInviteRequest = (publicId: string, payload: SharingInviteWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/members`, payload)
}

export const userSharingGroupRespondInvitationRequest = (publicId: string, payload: SharingInvitationWrite): Promise<AxiosResponse<SharingInvitationOut>> => {
  return api.patch<SharingInvitationOut>(`/api/sharing/groups/${publicId}/members/me`, payload)
}

export const userSharingGroupProposeTermsRequest = (publicId: string, payload: SharingTermsWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.post<SharingGroupOut>(`/api/sharing/groups/${publicId}/terms`, payload)
}

export const userSharingGroupVoteTermsRequest = (publicId: string, termsPublicId: string, payload: SharingTermsVoteWrite): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.patch<SharingGroupOut>(`/api/sharing/groups/${publicId}/terms/${termsPublicId}/votes`, payload)
}

export const userSharingGroupDeleteRequest = (publicId: string): Promise<AxiosResponse<SharingGroupOut>> => {
  return api.delete<SharingGroupOut>(`/api/sharing/groups/${publicId}`)
}