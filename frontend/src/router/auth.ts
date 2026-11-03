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
    },
    {
      path: '/reset-password',
      name: 'reset-password',
      component: () => import('@/views/public/auth/ResetPassword.vue'),
      meta: {
        transition: 'fade',
        title: "Reset password"
      }
    },
    {
      path: '/forgot-password',
      name: 'forgot-password',
      component: () => import('@/views/public/auth/ForgotPassword.vue'),
      meta: {
        transition: 'fade',
        title: "Forgot password"
      }
    },
  ]
}