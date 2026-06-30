export default {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/dashboard/DashboardLayout.vue'),
    meta: {
        requiresAuth: true,
    },
}