<script setup lang="ts">
</script>

<template>
  <header id="header" class="fixed top-0 z-50 w-full border-b border-zinc-200 dark:border-white/10 bg-white/80 dark:bg-zinc-950/70 backdrop-blur-md transition-colors">
    <div class="flex items-center justify-between px-6 py-4 md:px-10">
      <div class="flex items-center gap-3">
        <img src="@/assets/logo.min.svg" alt="logo" class="w-10 h-10 lg:w-12 lg:h-12" />
        <span class="text-xl lg:text-2xl font-display font-medium tracking-tight text-zinc-900 dark:text-white select-none">
          Budget Manager
        </span>
      </div>

      <nav>
        <ul class="flex items-center gap-3">
          <li>
            <RouterLink to="/login"
              class="text-sm font-medium text-zinc-700 dark:text-zinc-300 hover:text-royalblue-600 dark:hover:text-royalblue-400 px-4 py-2 rounded-full border border-zinc-300 dark:border-white/15 hover:border-royalblue-400 dark:hover:border-royalblue-500 transition-colors duration-200">
              Login
            </RouterLink>
          </li>
          <li class="hidden md:block">
            <RouterLink to="/signup"
              class="text-sm font-medium text-white bg-royalblue-500 hover:bg-royalblue-600 px-4 py-2 rounded-full shadow-[0_0_20px_-4px_var(--color-royalblue-500)] transition-colors duration-200">
              Sign up
            </RouterLink>
          </li>
        </ul>
      </nav>
    </div>
  </header>
</template>

<style scoped>
</style>