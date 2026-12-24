<script setup>
import { useRouter, useRoute } from 'vue-router'
import { computed, nextTick, onUnmounted, ref, provide } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { useDogsStore } from '@/stores/dogs'
import { dropDrafts } from '@/utils/draft'
import { useSlidingPill } from '@/utils/motion'
const auth = useAuthStore()
const router = useRouter(),
  route = useRoute()
// 로그인·가입 화면끼리 오갈 때는 처음 돌아가려던 주소를 그대로 넘긴다.
const returnPath = computed(() =>
  ['login', 'signup'].includes(route.name) ? route.query.next : route.fullPath,
)
const menu = ref(null)
useSlidingPill(menu, '.router-link-active, .active', () => route.path)
const toast = ref('')
const announcement = ref('')
let timer
function dismissToast() {
  clearTimeout(timer)
  toast.value = ''
  announcement.value = ''
}
async function notify(text) {
  clearTimeout(timer)
  toast.value = text
  timer = setTimeout(dismissToast, 3200)
  // 같은 문구도 다시 읽도록 화면에 보이는 상자와 별도로 갱신한다.
  announcement.value = ''
  await nextTick()
  announcement.value = toast.value
}
provide('notify', notify)
onUnmounted(() => clearTimeout(timer))
async function logout() {
  try {
    await auth.logout()
  } catch {
    notify('이 기기에서 로그아웃했어요. 서버 연결을 확인해 주세요.')
  }
  useDogsStore().list = []
  dropDrafts()
  await router.push('/')
}
</script>
<template>
  <header class="top">
    <div class="wrap top-row">
      <RouterLink class="brand" to="/"
        ><img width="42" height="42" src="/dog.png" alt="" />댕댕트립</RouterLink
      >
      <nav ref="menu" aria-label="주 메뉴">
        <RouterLink to="/">홈</RouterLink>
        <RouterLink to="/places" :class="{ active: route.name === 'place' }">장소 찾기</RouterLink>
        <RouterLink to="/courses/new" :class="{ active: ['course', 'shared'].includes(route.name) }"
          >댕댕 코스</RouterLink
        >
        <RouterLink to="/community" :class="{ active: /^\/(community|reviews)\//.test(route.path) }"
          >커뮤니티</RouterLink
        >
        <RouterLink to="/my/courses">내 코스</RouterLink>
      </nav>
      <div class="user-actions">
        <template v-if="auth.isLoggedIn">
          <RouterLink class="outline" to="/dogs">내 강아지</RouterLink>
          <RouterLink class="link" to="/account">내 계정</RouterLink>
          <button type="button" class="link" @click="logout">로그아웃</button>
        </template>
        <template v-else>
          <RouterLink class="outline" :to="{ path: '/login', query: { next: returnPath } }">
            <svg
              width="17"
              height="17"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.9"
              aria-hidden="true"
            >
              <circle cx="12" cy="7" r="4" />
              <path d="M4 22v-2a8 6 0 1 1 16 0v2" /></svg
            >로그인
          </RouterLink>
          <RouterLink
            class="primary signup-link"
            :to="{ path: '/signup', query: { next: returnPath } }"
            >회원가입</RouterLink
          >
        </template>
      </div>
    </div>
  </header>
  <main class="wrap">
    <Transition name="toast">
      <div class="toast" v-if="toast">
        <span aria-hidden="true">{{ toast }}</span>
        <button type="button" class="link" aria-label="알림 닫기" @click="dismissToast">×</button>
      </div>
    </Transition>
    <RouterView v-slot="{ Component }"><component :is="Component" :key="route.path" /></RouterView>
  </main>
  <footer class="site-footer">
    <div class="wrap">
      <p>동반 규정은 바뀔 수 있어요. 방문 전에 장소에 한 번 더 확인해 주세요.</p>
    </div>
  </footer>
  <div class="sr-only" role="status" aria-live="polite">{{ announcement }}</div>
</template>
