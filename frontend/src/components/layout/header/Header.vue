<script setup lang="ts">

</script>

<template>
  <header id="header" class="fixed top-0 z-50 w-full">
    <div class="flex items-center justify-between md:px-10 md:py-4 bg-white border-b border-zinc-200">
      <div class="flex items-center gap-2 lg:gap-4">
        <img src="@/assets/logo.svg" alt="logo" class="w-16 h-16"/>
        <span class="text-xl lg:text-3xl font-light select-none text-black">Budget Manager</span>
      </div>
      <div>
        <nav>
          <ul class="flex space-x-6 xl-space-x-12 text-lg font-medium">
            <li>
              <RouterLink to="/login"
                          class="text-blue-700 hover:text-black font-noto dark:hover:text-blue-500 bg-white hover:bg-zinc-100 px-3 py-2 rounded-full border border-blue-300 hover:border-gray-300 duration-200">
                Login
              </RouterLink>
            </li>
            <li class="hidden md:block">
              <RouterLink to="/signup"
                          class="text-white hover:text-blue-600 dark:hover:text-blue-800 hover:bg-white bg-blue-500 px-3 py-2 border border-transparent hover:border-blue-300 rounded-full duration-200">
                Sign up
              </RouterLink>
            </li>
          </ul>
        </nav>
      </div>
    </div>
  </header>
</template>

<style scoped>

</style>