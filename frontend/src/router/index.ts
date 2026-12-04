import { createRouter, createWebHistory } from 'vue-router';
import { useUserStore } from '../stores/user';

import { enrollment, homePage } from '../access';

const routes = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('../views/LoginView.vue'),
    meta: { requiresAuth: false },
  },
  {
    path: '/register',
    name: 'Register',
    component: () => import('../views/RegisterView.vue'),
    meta: { requiresAuth: false },
  },
  {
    path: '/chat',
    name: 'Chat',
    component: () => import('../views/ChatView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/plaza',
    component: () => import('../views/PlazaView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/profile',
    component: () => import('../views/ProfileView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/recovery',
    component: () => import('../views/RecoveryView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/certificate',
    name: 'Certificate',
    component: () => import('../views/CertificateView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/',
    redirect: homePage,
  },
];

const router = createRouter({
  history: createWebHistory(),
  routes,
});

// 全局路由守卫
router.beforeEach(async (to, _from, next) => {
  if ((enrollment && ['/chat', '/profile', '/plaza'].includes(to.path)) || (!enrollment && to.path === '/register')) {
    next(homePage);
    return;
  }
  const userStore = useUserStore();

  // 已登录用户访问登录/注册页，自动跳转到聊天页
  if (!to.meta.requiresAuth && userStore.isLogin) {
    next(homePage);
    return;
  }

  // 需要登录的页面，校验登录态
  if (to.meta.requiresAuth && !userStore.isLogin) {
    const isLogin = await userStore.fetchUserInfo();
    isLogin ? next() : next('/login');
    return;
  }

  next();
});

export default router;
