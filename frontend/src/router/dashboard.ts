export default {
    path: '/dashboard',
    name: 'dashboard',
    component: () => import('@/views/dashboard/DashboardLayout.vue'),
    meta: {
        requiresAuth: true,
    },
    children: [
        {
            path: '',
            redirect: {name: 'dashboard-overview'},
        },
        {
            path: 'overview',
            name: 'dashboard-overview',
            component: () => import('@/views/dashboard/Overview.vue'),
            meta: {transition: "fade"}
        },
        {
            path: 'accounts',
            name: 'dashboard-accounts',
            component: () => import('@views/dashboard/Accounts.vue'),
            meta: {transition: "fade"}
        },
        {   
            path: 'categories',
            name: 'dashboard-categories',
            component: () => import('@/views/dashboard/Categories.vue'),
            meta: {transition: "fade"}
        },
        {
            path: 'recurring',
            name: 'dashboard-recurring',
            component: () => import('@/views/dashboard/Recurring.vue'),
            meta: {transition: "fade"}
        },
        {
            path: 'shared',
            name: 'dashboard-shared',
            component: () => import('@/views/dashboard/Shared.vue'),
            meta: {transition: "fade"}
        },
        {
            path: 'settings',
            name: 'dashboard-settings',
            component: () => import('@/views/dashboard/Settings.vue'),
            meta: {transition: "fade"}
        },
    ],
}