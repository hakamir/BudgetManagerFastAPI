import api from './axios';
import type {Category} from "@api/category.ts";
import type {AxiosResponse} from "axios";
import type {AccountBase} from "@api/account.ts";


export const TransactionKind = {
  EXPENSE: 'expense',
  INCOME: 'income',
  TRANSFER: 'transfer',
} as const

export type TransactionKind = typeof TransactionKind[keyof typeof TransactionKind]


export interface RecurringTransactionSummary {
  public_id: string;
  label: string;
}


export interface TransactionListResponse {
  locale: string;
  total: number;
  limit: number;
  offset: number;
  items: TransactionOut[];
}


export interface SharingIncomeSummary {
  group_public_id: string;
  amount: string;
}


export interface TransactionOut {
  public_id: string;
  kind: TransactionKind;
  amount: number;
  currency: string;
  label: string;
  description: string | null;
  booked_on: Date;
  category: Category | null;
  account: AccountBase | null;
  counterparty_account: AccountBase | null;
  recurring_transaction: RecurringTransactionSummary | null;
  sharing_group_public_id: string | null;
  paid_by_user_public_id: string | null;
  sharing_income_allocations: SharingIncomeSummary[];
  created_at: Date;
  updated_at: Date;
}

export interface TransactionWriteBase {
  label: string;
  description: string;
  booked_on: string;
  amount: number;
  currency: string;
}

export interface TransactionEntryWrite extends TransactionWriteBase {
  kind: typeof TransactionKind.EXPENSE | typeof TransactionKind.INCOME;
  account_public_id: string;
  category_public_id: string;
}

export interface TransactionTransferWrite extends TransactionWriteBase {
  kind: typeof TransactionKind.TRANSFER;
  from_account_public_id: string;
  to_account_public_id: string;
}

export type TransactionCreate = TransactionEntryWrite | TransactionTransferWrite;

export type TransactionUpdate = TransactionCreate;

export interface TransactionRequestParams {
  limit?: number
  offset?: number
  locale?: string
  accountPublicId?: string | null
  bookedFrom?: string | null
  bookedTo?: string | null
  categoryGroupPublicIds?: string[]
  sharingGroupPublicId?: string | null
}


export const SearchMatchField = {
  LABEL: 'label',
  DESCRIPTION: 'description',
  CATEGORY: 'category',
  CATEGORY_GROUP: 'category_group',
  AMOUNT: 'amount',
  DATE: 'date',
} as const

export type SearchMatchField = typeof SearchMatchField[keyof typeof SearchMatchField]

export interface TransactionSearchItem extends TransactionOut {
  matched_fields: SearchMatchField[]
}

export interface TransactionSearchResponse {
  locale: string
  query: string
  total: number
  limit: number
  offset: number
  items: TransactionSearchItem[]
}

export const userTransactionRequest = async ({
                                               limit = 50,
                                               offset = 0,
                                               categoryGroupPublicIds = [],
                                               locale = 'en-US',
                                               accountPublicId = null,
                                               bookedFrom = null,
                                               bookedTo = null,
                                               sharingGroupPublicId = null,
                                             }: TransactionRequestParams = {}): Promise<AxiosResponse<TransactionListResponse>> => {
  return api.get('/api/transactions', {
    params: {
      limit,
      offset,
      locale,
      account: accountPublicId,
      booked_from: bookedFrom,
      booked_to: bookedTo,
      category_group_public_ids: categoryGroupPublicIds,
      sharing_group: sharingGroupPublicId,

    },
    paramsSerializer: {
      indexes: null,
    }
  })
}

export const userTransactionCreateRequest = async (
  transaction: TransactionCreate[])
  : Promise<AxiosResponse<TransactionOut[]>> => {
  return api.post('/api/transactions', transaction)
}

export const userTransactionUpdateRequest = async (
  transaction_public_id: string,
  transaction: TransactionUpdate)
  : Promise<AxiosResponse<TransactionOut>> => {
  return api.put(`/api/transactions/${transaction_public_id}`, transaction)
}

export const userTransactionDeleteRequest = async (
  id: string) => {
  return api.delete(`/api/transactions/${id}`)
}


export const userTransactionSearchRequest = async (
  q: string,
  locale = 'en-US',
  limit = 10,
  offset = 0,
): Promise<AxiosResponse<TransactionSearchResponse>> => {
  return api.get<TransactionSearchResponse>(`/api/transactions/search`, {params: {q, locale, limit, offset}})
}