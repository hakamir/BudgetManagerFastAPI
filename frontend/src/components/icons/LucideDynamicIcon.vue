<script setup lang="ts">
import { computed } from 'vue';
import { ICON_REGISTRY, type IconKey } from "@/icons/registry.ts";
import { CircleQuestionMark } from '@lucide/vue';

const props = defineProps({
  name: { type: String, default: 'circle-help' },
  size: { type: Number, default: 24 },
  className: { type: String, default: '' },
});

const IconComponent = computed(() => {
  const key = props.name?.trim().toLowerCase() as IconKey;
  return ICON_REGISTRY[key] || CircleQuestionMark;
});
</script>

<template>
  <component :is="IconComponent" :size="size" :class="className" color="currentColor" />
</template>