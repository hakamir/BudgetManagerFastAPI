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
            name: 'dashboard-home',
            redirect: {name: 'dashboard-overview'},
        },
        {
            path: 'overview',
            name: 'dashboard-overview',
            component: () => import('@/views/dashboard/Overview.vue'),
            meta: {
                title: 'Overview',
                transition: "fade"
            }
        },
        {
            path: 'accounts',
            name: 'dashboard-accounts',
            component: () => import('@views/dashboard/Accounts.vue'),
            meta: {
                title: 'Accounts',
                transition: "fade"
            }
        },
        {
            path: "category-groups/:id",
            name: "category-group-detail",
            component: () => import("@views/dashboard/category-group/CategoryGroupDetail.vue"),
            props: true,
        },
        {
            path: 'recurring',
            name: 'dashboard-recurring',
            component: () => import('@/views/dashboard/Recurring.vue'),
            meta: {
                title: 'Recurring',
                transition: "fade"
            }
        },
        {
            path: 'shared',
            name: 'dashboard-shared',
            component: () => import('@/views/dashboard/Shared.vue'),
            meta: {
                title: 'Shared',
                transition: "fade"
            }
        },
        {
            path: 'settings',
            name: 'dashboard-settings',
            component: () => import('@/views/dashboard/Settings.vue'),
            meta: {
                title: 'Settings',
                transition: "fade"
            }
        },
    ],
}