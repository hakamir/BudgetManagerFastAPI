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
  currency: string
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

export interface RecurringTransactionListResponse  {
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
                                                      }: RecurringTransactionListParams): Promise<AxiosResponse<RecurringTransactionListResponse >> => {
  return api.get<RecurringTransactionListResponse >("/api/recurring", {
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