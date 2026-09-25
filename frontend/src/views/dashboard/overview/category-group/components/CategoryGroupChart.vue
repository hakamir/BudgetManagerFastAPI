<script setup lang="ts">
import {computed} from "vue";
import LineChart from "@components/charts/LineChart.vue";
import type {CategoryGroupAnalyticsResponse, SeriesPoint} from "@api/analytics.ts";
import type {ChartSeries} from "@utils/charts/types.ts";
import {colorForIndex, TOTAL_SERIES_COLOR} from "@utils/charts/palette.ts";
import {formatMoney} from "@utils/format.ts";

const props = defineProps<{
    data: CategoryGroupAnalyticsResponse;
    selectedCategoryIds: Set<string>;
}>();

const toDate = (isoDate: string) => new Date(`${isoDate}T00:00:00`);


const withoutInteriorZeroDays = (points: SeriesPoint[]): SeriesPoint[] => {
    if (points.length === 0) {
        return points;
    }

    const firstDate = points[0].date;
    const lastDate = points[points.length - 1].date;

    return points.filter((p) => p.amount !== 0 || p.date === firstDate || p.date === lastDate);
};

const toChartSeries = (
    id: string,
    label: string,
    color: string,
    points: SeriesPoint[],
    total: number,
): ChartSeries => ({
    id,
    label,
    color,
    total,
    points: withoutInteriorZeroDays(points).map((p) => ({
        x: toDate(p.date),
        y: p.amount,
        raw: p,
    })),
});

const totalSeries = computed<ChartSeries>(() =>
    toChartSeries(
        "total",
        `${props.data.category_group.name} (total)`,
        TOTAL_SERIES_COLOR,
        props.data.series,
        props.data.summary.total,
    )
);

const categorySeries = computed<ChartSeries[]>(() => {
    return props.data.categories
        .map((cat, index) => ({cat, index}))
        .filter(({cat}) => props.selectedCategoryIds.has(cat.category.public_id))
        .map(({cat, index}) =>
            toChartSeries(
                cat.category.public_id,
                cat.category.name,
                colorForIndex(index),
                cat.series,
                cat.total,
            )
        );
});

const chartSeries = computed<ChartSeries[]>(() => [totalSeries.value, ...categorySeries.value]);

const yFormat = (value: number) => formatMoney(value);
</script>

<template>
    <LineChart
        :series="chartSeries"
        :height="280"
        curve="step"
        :show-area="selectedCategoryIds.size === 0"
        :y-format="yFormat"
        :show-legend="chartSeries.length > 1"
        empty-label="No activity for this period."
    />
</template>