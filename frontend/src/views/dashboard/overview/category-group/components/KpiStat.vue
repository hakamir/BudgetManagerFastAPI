<script setup lang="ts">
defineProps<{
    label: string;
    value: string;
    hint?: string;
    trend?: string;
    trendClass?: string;
}>();
</script>

<template>
    <div
        class="rounded-xl border border-zinc-200/80 dark:border-white/10
               bg-zinc-50/70 dark:bg-white/2.5 p-4 flex flex-col gap-1.5"
    >
        <span class="text-xs text-zinc-500 dark:text-zinc-400 lowercase">{{ label }}</span>

        <div class="flex items-baseline gap-2">
            <span class="font-mono text-lg font-medium tabular-nums text-zinc-900 dark:text-white">
                {{ value }}
            </span>

            <span v-if="trend" class="text-xs font-mono tabular-nums" :class="trendClass">
                {{ trend }}
            </span>
        </div>

        <span v-if="hint" class="text-xs text-zinc-400 dark:text-zinc-500">
            {{ hint }}
        </span>
    </div>
</template>