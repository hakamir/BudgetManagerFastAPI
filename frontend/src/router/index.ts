import {createRouter, createWebHistory} from "vue-router";
import home from "./home.ts";
import auth from "./auth.ts";
import dashboard from "./dashboard.ts";
import {useAuthStore} from "@stores/auth.ts";
import onboarding from "@router/onboarding.ts";
import {useUserStore} from "@stores/user.ts";
import {useOnboardingStore} from "@stores/onboarding.ts";
import {setResetToken} from "@utils/resetToken.ts";

const routes = [
  home,
  auth,
  dashboard,
  onboarding,
  {path: '/:pathMatch(.*)*', redirect: '/'}
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach(async (to) => {
  // Reset link: move the token out of the URL before anything else (no await above this)
  if (to.name === 'reset-password' && to.hash) {
    setResetToken(new URLSearchParams(to.hash.slice(1)).get('token') || null)
    return {path: to.path, query: to.query, hash: '', replace: true}
  }

  document.title = String(to.meta?.title ? `Budget Manager – ${to.meta?.title}` : "Budget Manager")

  const authStore = useAuthStore()
  const userStore = useUserStore()
  const onboardingStore = useOnboardingStore()

  await authStore.initialize()

  if (to.meta.requiresAuth && !authStore.isAuthenticated()) {
    return {name: 'login'}
  }

  if (to.meta.requiresAuth && authStore.isAuthenticated()) {
    await userStore.fetchUserProfile()

    const status = await onboardingStore.fetchOnboardingStatus()

    const isOnboardingRoute = to.path.startsWith('/onboarding')

    if (!status.is_complete && !isOnboardingRoute) {
      return `/onboarding/${status.next_step}`
    }

    if (status.is_complete && isOnboardingRoute) {
      return {name: 'dashboard-overview'}
    }
  }
})

export default router;