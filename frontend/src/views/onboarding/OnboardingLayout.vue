<script setup lang="ts">
</script>

<template>
  <div
      class="relative min-h-screen bg-white dark:bg-zinc-950 overflow-hidden transition-colors duration-300"
  >
    <div
        class="absolute -top-32 left-1/2 -translate-x-1/2 w-[34rem] h-[34rem] rounded-full bg-royalblue-500/15 dark:bg-royalblue-500/20 blur-3xl pointer-events-none"
    />

    <main class="relative flex min-h-screen items-center justify-center px-4 py-12">
      <div class="w-full max-w-2xl">
        <RouterView />
      </div>
    </main>
  </div>
</template>

<style scoped>
</style>