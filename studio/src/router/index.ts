/**
 * 路由表。
 *
 * 应用只有一个「创作」页：布局外壳（创作区 / 作品库 / 底部播放器）常驻在 App.vue，
 * 中间列由路由驱动；作品库与播放器常驻右侧与底部，不单独占路由。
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

/** 路由标题同步到浏览器标签 */
router.afterEach((to) => {
  const title = (to.meta.title as string | undefined) ?? '创作'
  document.title = `${title} · ACE Music`
})

export default router
