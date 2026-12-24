import { createRouter, createWebHashHistory } from 'vue-router'

import { useAuthStore } from '@/stores/auth'
import { setTitle } from '@/utils/title'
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
    path: '/account',
    name: 'account',
    component: () => import('@/views/AccountView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
  },
]

// 브라우저 탭에 쓰는 화면 이름. 장소와 코스의 이름은 받은 뒤 각 화면이 바꿔 쓴다.
const TITLES = {
  community: '커뮤니티',
  'course-posts': '바로 담는 코스',
  'recommended-courses': '보호자들의 추천 코스',
  'course-post-new': '내 코스 공개하기',
  'course-post': '공개한 코스',
  'recommended-new': '추천 코스 올리기',
  'recommended-edit': '추천 코스 수정',
  'recommended-course': '추천 코스',
  reviews: '장소 후기',
  'review-new': '후기 쓰기',
  'review-edit': '후기 수정',
  review: '방문 후기',
  shared: '공유받은 댕댕 코스',
  login: '로그인',
  signup: '회원가입',
  dogs: '내 강아지',
  'dog-create': '강아지 등록',
  'dog-edit': '강아지 수정',
  places: '장소 찾기',
  place: '장소 상세',
  builder: '댕댕 코스',
  course: '저장한 코스',
  'my-courses': '내 코스',
  account: '내 계정',
  'not-found': '페이지를 찾을 수 없어요',
}

/** 화면에 들어가기 전 문지기: 로그인이 필요한데 안 했으면 로그인 화면으로 (원래 주소는 next에 기억) */
export async function authGuard(to) {
  const auth = useAuthStore()
  if (!auth.isLoggedIn) await auth.restore() // 새로고침 직후라면 먼저 복구를 시도
  if (to.meta.requiresAuth && !auth.isLoggedIn) {
    return { name: 'login', query: { next: to.fullPath } }
  }
}

/**
 * 뒤로 왔을 때 보던 자리로 되돌린다. 목록을 다시 받아 화면이 충분히 길어질 때까지 기다리고,
 * 그사이 사람이 먼저 움직이거나 다른 화면으로 가면 그만둔다.
 */
function whenTall(position, here) {
  return new Promise((resolve) => {
    const until = performance.now() + 5000
    const stop = new AbortController()
    let moved = false
    for (const name of ['wheel', 'touchstart', 'pointerdown', 'keydown'])
      addEventListener(name, () => (moved = true), { passive: true, signal: stop.signal })
    ;(function look() {
      const tall = document.documentElement.scrollHeight - innerHeight >= position.top
      const given = moved || !here() || performance.now() > until
      if (!tall && !given) return requestAnimationFrame(look)
      stop.abort()
      resolve(tall && !moved && here() ? position : false)
    })()
  })
}

const router = createRouter({
  // GitHub Pages는 새로고침할 때 /places 같은 주소를 찾지 못한다. # 뒤의 주소는 서버로 가지 않아 안전하다.
  history: createWebHashHistory(),
  routes,
  scrollBehavior(to, from, saved) {
    if (saved) return whenTall(saved, () => router.currentRoute.value.fullPath === to.fullPath)
    if (to.path !== from.path) return { top: 0 }
  },
})
router.beforeEach(authGuard)
router.afterEach((to, from) => {
  if (to.path !== from.path || !from.matched.length) setTitle(TITLES[to.name])
})
export default router
// endregion
