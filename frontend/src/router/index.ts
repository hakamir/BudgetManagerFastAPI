import {createRouter, createWebHistory} from "vue-router";
import home from "./home.ts";
import auth from "./auth.ts";
import dashboard from "./dashboard.ts";
import {useAuthStore} from "@stores/auth.ts";
import onboarding from "@router/onboarding.ts";
import {useUserStore} from "@stores/user.ts";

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
    const authStore = useAuthStore()
    const userStore = useUserStore()

    await authStore.initialize()

    document.title = String(to.meta?.title ? `Budget Manager – ${to.meta?.title}` : "Budget Manager")

    if (to.meta.requiresAuth && !authStore.isAuthenticated()) {
        return { name: 'login' }
    }

    if (authStore.isAuthenticated()) {
        await userStore.fetchUserProfile()

        const completed = userStore.user?.profile.is_completed

        if (!completed && !to.path.startsWith("/onboarding")) {
            return { name: 'onboarding-profile' }
        }

        if (completed && to.path.startsWith("/onboarding")) {
            return { name: 'dashboard-overview' }
        }
    }
})

export default router;