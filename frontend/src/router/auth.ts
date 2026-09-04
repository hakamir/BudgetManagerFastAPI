export default {
    path: '/auth',
    name: 'auth',
    children: [
        {
            path: '/signup',
            name: 'signup',
            component: () => import('@views/public/auth/SignUp.vue'),
            meta: {
                transition: 'fade',
                title: "Sign up"
            }
        },
        {
            path: '/login',
            name: 'login',
            component: () => import('@views/public/auth/Login.vue'),
            meta: {
                transition: 'fade',
                title: "Login"
            }
        }
    ]
}