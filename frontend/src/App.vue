<script setup lang="ts">
</script>

<template>
<RouterView v-slot="{ Component, route }">
  <Transition :name="route.meta.transition || 'none'" mode="out-in">
    <component :is="Component" />
  </Transition>
</RouterView>
</template>

<style>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.25s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

@media (prefers-reduced-motion: reduce) {
  .fade-enter-active,
  .fade-leave-active {
    transition: none;
  }
}
</style>