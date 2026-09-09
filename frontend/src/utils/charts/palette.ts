export const CATEGORY_CHART_PALETTE = [
    "#3b82f6", // royalblue-ish
    "#10b981", // emerald
    "#f59e0b", // amber
    "#f43f5e", // rose
    "#8b5cf6", // violet
    "#ec4899", // pink
    "#14b8a6", // teal
    "#f97316", // orange
] as const;

export const colorForIndex = (index: number): string =>
    CATEGORY_CHART_PALETTE[index % CATEGORY_CHART_PALETTE.length];

export const TOTAL_SERIES_COLOR = "#71717a"; // zinc-500