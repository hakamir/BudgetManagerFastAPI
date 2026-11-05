<script setup lang="ts">
import {computed, ref, watch} from 'vue'

// Size and font size come from the parent via class, e.g. class="size-20 text-2xl"
const props = defineProps<{
  src?: string | null
  name?: string
}>()

const failed = ref(false)
watch(() => props.src, () => {
  failed.value = false
})

const initials = computed(() => {
  const parts = (props.name ?? '').trim().split(/\s+/).filter(Boolean)
  return parts.slice(0, 2).map(p => p.charAt(0).toUpperCase()).join('') || '?'
})
</script>

<template>
  <div
      class="relative flex items-center justify-center overflow-hidden rounded-full select-none
             bg-royalblue-500/15 text-royalblue-500 font-display font-semibold"
  >
    <img
        v-if="src && !failed"
        :src="src"
        alt=""
        class="size-full object-cover"
        draggable="false"
        @error="failed = true"
    />
    <span v-else aria-hidden="true">{{ initials }}</span>
  </div>
</template>