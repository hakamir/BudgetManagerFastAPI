<script setup lang="ts">
import { computed, type Component } from 'vue';
import * as LucideIcons from '@lucide/vue';

const props = defineProps({
  name: { type: String, default: 'circle-help' },
  size: { type: Number, default: 24 },
  className: { type: String, default: '' },
});

const icons = LucideIcons as unknown as Record<string, Component>;

// kebab-case -> PascalCase : "graduation-cap" -> "GraduationCap"
function toPascalCase(str: string) {
  return str
    .split('-')
    .map(part => part.charAt(0).toUpperCase() + part.slice(1))
    .join('');
}

const IconComponent = computed(() => {
  const key = toPascalCase(props.name?.trim().toLowerCase() || 'circle-help');
  return icons[key] || icons.CircleQuestionMark;
});
</script>

<template>
  <component :is="IconComponent" :size="size" :class="className" color="currentColor" />
</template>