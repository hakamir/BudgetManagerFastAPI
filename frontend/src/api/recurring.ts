import type {TransactionKind} from "@api/transaction.ts";
import api from "./axios.ts";
import type {AxiosResponse} from "axios";
import type {Icon} from "@api/category.ts";

export type RecurrenceUnit = "day" | "week" | "month" | "year";

export interface RecurringPosting {
  account_public_id: string | null
  category_public_id: string | null
  category_name: string | null
  attributed_to_public_id: string | null
  amount: string
  icon: Icon | null
}

export interface RecurringTransaction {
  public_id: string
  kind: TransactionKind
  currency: string
  label: string
  description: string | null

  interval_unit: RecurrenceUnit
  interval_count: number
  anchor_to_month_end: boolean

  start_date: string
  end_date: string | null
  max_occurrences: number | null
  occurrences_generated: number

  next_run_on: string
  last_generated_on: string | null
  is_active: boolean

  postings: RecurringPosting[]
}

export interface RecurringTransactionListResponse {
  total: number
  limit: number
  offset: number
  items: RecurringTransaction[]
}

export interface RecurringTransactionListParams {
  locale: string
  limit: number
  offset: number
  accountId: string | null
  isActive: boolean | null
  kind: TransactionKind | null
  categoryGroupPublicIds: string[] | null
  nextRunFrom: string | null
  nextRunTo: string | null
}

export const userRecurringTransactionRequest = async ({
                                                        locale = "en-US",
                                                        limit = 10,
                                                        offset = 0,
                                                        accountId = null,
                                                        isActive = null,
                                                        kind = null,
                                                        categoryGroupPublicIds = null,
                                                        nextRunFrom = null,
                                                        nextRunTo = null
                                                      }: RecurringTransactionListParams): Promise<AxiosResponse<RecurringTransactionListResponse>> => {
  return api.get<RecurringTransactionListResponse>("/api/recurring", {
    params: {
      locale,
      limit,
      offset,
      account: accountId,
      is_active: isActive,
      kind,
      category_group_public_ids: categoryGroupPublicIds,
      next_run_from: nextRunFrom,
      next_run_to: nextRunTo
    },
    paramsSerializer: {
      indexes: null
    }
  });
}

export interface RecurringCreateBase {
  amount: number
  label: string
  description?: string | null
  currency: string

  interval_unit: RecurrenceUnit
  interval_count: number
  anchor_to_month_end: boolean

  start_date: string
  end_date?: string | null
  max_occurrences?: number | null

  generate_previous_transactions: boolean
}

export interface RecurringEntryWrite extends RecurringCreateBase {
  kind: typeof TransactionKind.EXPENSE | typeof TransactionKind.INCOME
  account_public_id: string
  category_public_id: string
}

export interface RecurringTransferWrite extends RecurringCreateBase {
  kind: typeof TransactionKind.TRANSFER
  from_account_public_id: string
  to_account_public_id: string
}

export type RecurringTransactionCreate = RecurringEntryWrite | RecurringTransferWrite

export const createUserRecurringTransactionRequest = async (
  payload: RecurringTransactionCreate,
  locale: string = "en-US",
): Promise<AxiosResponse<RecurringTransaction>> => {
  return api.post<RecurringTransaction>("/api/recurring", payload, {params: {locale}});
}


export interface RecurringStructuralBase {
  label: string
  description?: string | null

  interval_unit: RecurrenceUnit
  interval_count: number
  anchor_to_month_end: boolean

  end_date?: string | null
  max_occurrences?: number | null

  generate_previous_transactions: boolean
}

export interface RecurringEntryStructuralUpdate extends RecurringStructuralBase {
  kind: typeof TransactionKind.EXPENSE | typeof TransactionKind.INCOME
  account_public_id: string
  category_public_id: string
}

export interface RecurringTransferStructuralUpdate extends RecurringStructuralBase {
  kind: typeof TransactionKind.TRANSFER
  from_account_public_id: string
  to_account_public_id: string
}

export type RecurringTransactionStructuralUpdate =
  RecurringEntryStructuralUpdate | RecurringTransferStructuralUpdate

export const updateUserRecurringStructuralRequest = async (
  publicId: string,
  payload: RecurringTransactionStructuralUpdate,
  locale: string = "en-US",
): Promise<AxiosResponse<RecurringTransaction>> => {
  return api.patch<RecurringTransaction>(`/api/recurring/${publicId}`, payload, {params: {locale}});
}

export const deleteUserRecurringTransactionRequest = async (
  publicId: string,
  delete_transactions: boolean = false
): Promise<void> => {
  return api.delete(`/api/recurring/${publicId}`, {params: {delete_transactions}})
}

export interface RecurringRevision {
  public_id: string
  effective_from: string
  amount: string
}

export interface RecurringRevisionCreate {
  amount: number
  effective_from: string
  generate_previous_transactions: boolean
}

export interface RecurringRevisionCorrect {
  amount: number
  effective_from: string
}

export const userRecurringRevisionRequest = async (
  publicId: string
): Promise<AxiosResponse<RecurringRevision[]>> => {
  return api.get<RecurringRevision[]>(`/api/recurring/${publicId}/revisions`)
}

export const createUserRecurringRevisionRequest = async (
  publicId: string,
  payload: RecurringRevisionCreate,
  locale: string = "en-US",
): Promise<AxiosResponse<RecurringTransaction>> => {
  return api.post<RecurringTransaction>(`/api/recurring/${publicId}/revisions`, payload, {params: {locale}})
}

export const correctUserRecurringRevisionRequest = async (
  publicId: string,
  revisionId: string,
  payload: RecurringRevisionCorrect,
  locale: string = "en-US",
): Promise<AxiosResponse<RecurringTransaction>> => {
  return api.patch<RecurringTransaction>(`/api/recurring/${publicId}/revisions/${revisionId}`, payload, {params: {locale}})
}

export const deleteUserRecurringRevisionRequest = async (
  publicId: string,
  revisionId: string,
  locale: string = "en-US",
): Promise<AxiosResponse<RecurringTransaction>> => {
  return api.delete<RecurringTransaction>(`/api/recurring/${publicId}/revisions/${revisionId}`, {params: {locale}})
}