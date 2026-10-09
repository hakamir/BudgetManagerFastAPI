export default {
  path: '/dashboard',
  name: 'dashboard',
  component: () => import('@/views/dashboard/DashboardLayout.vue'),
  meta: {
    requiresAuth: true,
  },
  redirect: {name: 'dashboard-overview'},
  children: [
    {
      path: 'overview',
      component: () => import('@views/dashboard/overview/OverviewLayout.vue'),
      children: [
        {
          path: '',
          name: 'dashboard-overview',
          component: () => import('@views/dashboard/overview/Overview.vue'),
          meta: {
            title: 'Overview',
            transition: 'fade',
          },
        },
        {
          path: 'category-groups/:id',
          name: 'category-group-detail',
          component: () => import('@views/dashboard/overview/category-group/CategoryGroupDetail.vue'),
          props: true,
        },
      ],
    },
    {
      path: 'accounts',
      name: 'dashboard-accounts',
      component: () => import('@views/dashboard/accounts/Accounts.vue'),
      meta: {
        title: 'Accounts',
        transition: "fade"
      }
    },
    {
      path: 'recurring',
      name: 'dashboard-recurring',
      component: () => import('@views/dashboard/recurring/Recurring.vue'),
      meta: {
        title: 'Recurring',
        transition: "fade"
      }
    },
    {
      path: 'shared',
      name: 'dashboard-shared',
      component: () => import('@views/dashboard/shared/SharingGroupOverview.vue'),
      meta: {
        title: 'Shared',
        transition: "fade"
      }
    },
    {
      path: 'settings',
      name: 'dashboard-settings',
      component: () => import('@views/dashboard/settings/Settings.vue'),
      meta: {
        title: 'Settings',
        transition: "fade"
      }
    },
  ],
}