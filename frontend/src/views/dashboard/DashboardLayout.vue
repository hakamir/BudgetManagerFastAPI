<script setup lang="ts">
import Sidebar from "@views/dashboard/components/Sidebar.vue";
import Topbar from "@views/dashboard/components/Topbar.vue";
import {onMounted, ref} from "vue";
import {useTransactionStore} from "@stores/transaction";
import {useAccountStore} from "@stores/account.ts";

const sidebarOpen = ref(false)

const transactionStore = useTransactionStore()
const accountStore = useAccountStore()

onMounted(async () => {
  await transactionStore.fetchUserTransactions()
  await accountStore.fetchUserAccounts()
})

</script>

<template>
  <div class="h-dvh overflow-hidden bg-white dark:bg-zinc-950 transition-colors duration-300">
    <Sidebar :open="sidebarOpen" @close="sidebarOpen = false"/>
    <div class="lg:pl-64 h-full flex flex-col">
      <Topbar @toggle-sidebar="sidebarOpen = !sidebarOpen"/>
      <main class="flex-1 min-h-0 p-6 lg:p-10">
        <RouterView v-slot="{ Component, route }">
          <Transition :name="route.meta.transition || 'none'" mode="out-in">
            <component :is="Component"/>
          </Transition>
        </RouterView>
      </main>
    </div>
  </div>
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