export default {
    path: '/',
    name: "home",
    component: () => import('@views/public/home/Home.vue'),
    meta: {
        requiresAuth: false,
        title: "Home"
    },
}