import { createRouter, createWebHashHistory } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import HomeView from '@/views/HomeView.vue'

// region: router
export const routes = [
  { path: '/community', name: 'community', component: () => import('@/views/CommunityView.vue') },
  ...['courses', 'recommended'].map((board) => ({
    path: '/community/' + board,
    name: board === 'courses' ? 'course-posts' : 'recommended-courses',
    component: () => import('@/views/CourseBoardView.vue'),
  })),
  {
    path: '/community/courses/new',
    name: 'course-post-new',
    component: () => import('@/views/CoursePublishView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/community/courses/:postId(\\d+)',
    name: 'course-post',
    component: () => import('@/views/CoursePostView.vue'),
  },
  ...['new', ':id(\\d+)/edit'].map((path, i) => ({
    path: '/community/recommended/' + path,
    name: ['recommended-new', 'recommended-edit'][i],
    component: () => import('@/views/RecommendedFormView.vue'),
    meta: { requiresAuth: true },
  })),
  {
    path: '/community/recommended/:id(\\d+)',
    name: 'recommended-course',
    component: () => import('@/views/RecommendedCourseView.vue'),
  },
  {
    path: '/community/reviews',
    name: 'reviews',
    component: () => import('@/views/ReviewsView.vue'),
  },
  // 예전 후기 목록 주소. 장소 조건 같은 쿼리는 그대로 넘어간다.
  { path: '/reviews', redirect: '/community/reviews' },
  ...['/reviews/new', '/reviews/:reviewId/edit'].map((path, i) => ({
    path,
    name: ['review-new', 'review-edit'][i],
    component: () => import('@/views/ReviewFormView.vue'),
    meta: { requiresAuth: true },
  })),
  {
    path: '/reviews/:reviewId',
    name: 'review',
    component: () => import('@/views/ReviewDetailView.vue'),
  },
  {
    path: '/shared/:token',
    name: 'shared',
    component: () => import('@/views/SharedCourseView.vue'),
  },
  { path: '/', name: 'home', component: HomeView },
  { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue') },
  { path: '/signup', name: 'signup', component: () => import('@/views/LoginView.vue') },
  ...['/dogs', '/dogs/new', '/dogs/:dogId/edit'].map((path, i) => ({
    path,
    name: ['dogs', 'dog-create', 'dog-edit'][i],
    component: () => import('@/views/DogListView.vue'),
    meta: { requiresAuth: true },
  })),
  { path: '/places', name: 'places', component: () => import('@/views/PlaceSearchView.vue') },
  {
    path: '/places/:placeId',
    name: 'place',
    component: () => import('@/views/PlaceDetailView.vue'),
  },
  { path: '/courses/new', name: 'builder', component: () => import('@/views/CourseView.vue') },
  {
    path: '/courses/:courseId',
    name: 'course',
    component: () => import('@/views/CourseView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/my/courses',
    name: 'my-courses',
    component: () => import('@/views/MyCourseView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
  },
]

/** 화면에 들어가기 전 문지기: 로그인이 필요한데 안 했으면 로그인 화면으로 (원래 주소는 next에 기억) */
export async function authGuard(to) {
  const auth = useAuthStore()
  if (!auth.isLoggedIn) await auth.restore() // 새로고침 직후라면 먼저 복구를 시도
  if (to.meta.requiresAuth && !auth.isLoggedIn) {
    return { name: 'login', query: { next: to.fullPath } }
  }
}

const router = createRouter({
  // GitHub Pages는 새로고침할 때 /places 같은 주소를 찾지 못한다. # 뒤의 주소는 서버로 가지 않아 안전하다.
  history: createWebHashHistory(),
  routes,
  scrollBehavior(to, from, saved) {
    if (saved) return saved
    if (to.path !== from.path) return { top: 0 }
  },
})
router.beforeEach(authGuard)
export default router
// endregion
