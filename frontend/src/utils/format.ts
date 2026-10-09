export const formatMoney = (
    value: number,
    options: { locale?: string; currency?: string } = {}
): string => {
    const {locale = "fr-FR", currency = "EUR"} = options;

    return value.toLocaleString(locale, {
        style: "currency",
        currency,
    });
};

export const formatPercentage = (
    value: number | null,
    options: { showSign?: boolean } = {}
): string => {
    if (value === null || !Number.isFinite(value)) {
        return "—";
    }

    const {showSign = true} = options;
    const sign = showSign && value > 0 ? "+" : "";

    return `${sign}${value.toFixed(1)} %`;
};

// Conditional styling aid: an increase in spending is "negative",
// an increase in income is "positive". Reversed depending on context.
export const trendClass = (
    change: number | null,
    context: "positive_is_good" | "negative_is_good"
): string => {
    if (change === null || !Number.isFinite(change) || change === 0) {
        return "text-zinc-400 dark:text-zinc-500";
    }

    const isGood =
        context === "positive_is_good" ? change > 0 : change < 0;

    return isGood
        ? "text-emerald-500 dark:text-emerald-400"
        : "text-rose-500 dark:text-rose-400";
};


export const formatDate = (date: string | Date) =>
    new Intl.DateTimeFormat(undefined, {
      day: "numeric",
      month: "short",
      year: "numeric",
    }).format(new Date(date));