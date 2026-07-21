import {createRouter, createWebHistory} from "vue-router";
import home from "./home.ts";
import auth from "./auth.ts";
import dashboard from "./dashboard.ts";
import {useAuthStore} from "@stores/auth.ts";

const routes = [
    home,
    auth,
    dashboard,
    {path: '/:pathMatch(.*)*', redirect: '/'}
]

const router = createRouter({
    history: createWebHistory(),
    routes
})
router.beforeEach(async (to) => {
    const authStore = useAuthStore()
    await authStore.initialize()

    if (to.meta.requiresAuth && !authStore.isAuthenticated()) {
        return { name: 'login' }
    }
})

export default router;