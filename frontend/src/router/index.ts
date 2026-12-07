/**
 * Vue Router 配置
 */
import { createRouter, createWebHistory, RouteRecordRaw } from 'vue-router'
import ExtractionPage from '@/views/ExtractionPage.vue'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    redirect: '/extraction'
  },
  {
    path: '/extraction',
    name: 'Extraction',
    component: ExtractionPage,
    meta: {
      title: '图纸信息提取',
      icon: 'Document'
    }
  },
  {
    path: '/callouts',
    name: 'Callouts',
    component: () => import('@/views/CalloutPage.vue'),
    meta: {
      title: '符号级高精度提取',
      icon: 'Aim'
    }
  },
  {
    path: '/history',
    name: 'History',
    component: () => import('@/views/HistoryPage.vue'),
    meta: {
      title: '历史提取任务',
      icon: 'Clock'
    }
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    component: () => import('@/views/NotFound.vue'),
    meta: {
      title: '页面不存在'
    }
  }
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes
})

// 路由守卫
router.beforeEach((to, from, next) => {
  // 设置页面标题
  if (to.meta?.title) {
    document.title = `${to.meta.title} - 工程图纸信息提取系统`
  }
  next()
})

export default router
