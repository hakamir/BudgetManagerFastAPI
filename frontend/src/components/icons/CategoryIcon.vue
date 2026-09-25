<script setup lang="ts">
import { computed } from 'vue'
import { CircleDashed } from '@lucide/vue'
import { ICON_REGISTRY } from '@/icons/registry.ts'

const props = withDefaults(
  defineProps<{
    // Icon.src as returned by the API. Nullable: icon_id is ON DELETE SET NULL.
    src?: string | null
    size?: number
  }>(),
  { src: null, size: 20 },
)

// Falls back rather than throwing: the catalogue can grow server-side before
// the frontend is rebuilt, and an unknown key must not blank out the row.
const icon = computed(() => (props.src && ICON_REGISTRY[props.src as keyof typeof ICON_REGISTRY]) || CircleDashed)
</script>

<template>
  <component :is="icon" :size="size" aria-hidden="true" />
</template>

<style scoped></style>
