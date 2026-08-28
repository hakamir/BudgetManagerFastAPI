import {SearchMatchField} from "@api/transaction.ts"

export const SEARCH_MATCH_BADGE: Record<SearchMatchField, { label: string; classes: string }> = {
    [SearchMatchField.LABEL]: {
        label: "Label",
        classes: "bg-royalblue-500/10 text-royalblue-600 dark:text-royalblue-400",
    },
    [SearchMatchField.DESCRIPTION]: {
        label: "Description",
        classes: "bg-zinc-200/70 dark:bg-white/10 text-zinc-600 dark:text-zinc-400",
    },
    [SearchMatchField.CATEGORY]: {
        label: "Category",
        classes: "bg-violet-500/10 text-violet-600 dark:text-violet-400",
    },
    [SearchMatchField.CATEGORY_GROUP]: {
        label: "Group",
        classes: "bg-indigo-500/10 text-indigo-600 dark:text-indigo-400",
    },
    [SearchMatchField.AMOUNT]: {
        label: "Amount",
        classes: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400",
    },
    [SearchMatchField.DATE]: {
        label: "Date",
        classes: "bg-amber-500/10 text-amber-600 dark:text-amber-400",
    },
}