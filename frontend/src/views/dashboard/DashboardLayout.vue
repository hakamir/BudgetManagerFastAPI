<script setup lang="ts">
import Sidebar from "@views/dashboard/components/Sidebar.vue";
import Topbar from "@views/dashboard/components/Topbar.vue";
import {onMounted, ref} from "vue";
import {useTransactionStore} from "@stores/transaction";

const sidebarOpen = ref(false)

const transactionStore = useTransactionStore()

onMounted(async () => {
  await transactionStore.fetchUserTransactions()
})

</script>

<template>
  <div class="min-h-screen bg-white dark:bg-zinc-950 transition-colors duration-300">
    <Sidebar :open="sidebarOpen" @close="sidebarOpen = false"/>
    <div class="lg:pl-64">
      <Topbar @toggle-sidebar="sidebarOpen = !sidebarOpen"/>
      <main class="p-6 lg:p-10">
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