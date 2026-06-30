import {createRouter, createWebHistory} from "vue-router";
import home from "./home.ts";
import auth from "./auth.ts";
import dashboard from "./dashboard.ts";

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

export default router;