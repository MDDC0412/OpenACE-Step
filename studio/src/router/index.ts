/**
 * 路由表。
 *
 * P2 只有「创作」页：布局外壳（左导航 / 右作品库 / 底部播放器）常驻在 App.vue，
 * 中间列由路由驱动。整页作品库视图留给 P4，届时再加 `/library` 路由。
 */

import { createRouter, createWebHistory } from 'vue-router'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/create' },
    {
      path: '/create',
      name: 'create',
      component: () => import('@/views/CreateView.vue'),
      meta: { title: '创作' },
    },
    { path: '/:pathMatch(.*)*', redirect: '/create' },
  ],
})

export default router
