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
            redirect: {name: 'onboarding-profile'},
        },
        {
            path: 'profile',
            name: 'onboarding-profile',
            component: () => import('@/views/onboarding/OnboardingProfileView.vue'),
            meta: {
                title: 'Onboarding Profile'
            }
        }
    ]
}