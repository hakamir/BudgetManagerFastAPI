export default {
    path: '/onboarding',
    name: 'onboarding',
    component: () => import('@/views/onboarding/OnboardingLayout.vue'),
    meta: {
        requiresAuth: true,
    },
    children: [
        {
            path: '',
            name: 'onboarding-home',
            redirect: {name: 'onboarding-profile'},
        },
        {
            path: 'profile',
            name: 'onboarding-profile',
            component: () => import('@/views/onboarding/OnboardingProfileView.vue'),
            meta: {
                requiresAuth: true,
                title: 'Onboarding Profile'
            }
        },
        {
            path: 'account',
            name: 'onboarding-account',
            component: () => import('@/views/onboarding/OnboardingAccountView.vue'),
            meta: {
                requiresAuth: true,
                title: 'Onboarding Account'
            }
        }
    ]
}