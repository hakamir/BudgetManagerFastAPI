export default {
    path: '/auth',
    name: 'auth',
    children: [
        {
            path: '/signup',
            name: 'signup',
            component: () => import('@views/public/auth/SignUp.vue'),
        },
        {
            path: '/login',
            name: 'login',
            component: () => import('@views/public/auth/Login.vue'),
        }
    ]
}