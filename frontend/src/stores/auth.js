import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { authApi } from '@/api/auth'
import { oneTabAtATime, sessionEnded } from '@/api/http'

// region: auth_store
export const useAuthStore = defineStore('auth', () => {
  const user = ref(null)
  const accessToken = ref('') // 메모리에만! 새로고침하면 사라져서 훔쳐 가기 어려워요
  // 새로고침할 때 서버에 닿지 못했을 뿐이라면 로그인은 그대로예요. access는 다음 요청 때 받아요.
  const waiting = ref(false)
  const isLoggedIn = computed(() => !!accessToken.value || waiting.value)

  function keep({ access, refresh }) {
    accessToken.value = access
    localStorage.setItem('refresh', refresh)
  }

  async function login(email, password) {
    const data = await authApi.login(email, password)
    keep(data)
    user.value = data.user
  }

  /** 새로고침 직후 한 번: 저장해 둔 refresh로 access를 다시 받아요 */
  async function restore() {
    if (!localStorage.getItem('refresh') || accessToken.value) return
    try {
      await oneTabAtATime(async () => keep(await authApi.refresh(localStorage.getItem('refresh'))))
      const me = await authApi.me()
      user.value = { id: me.id, nickname: me.nickname }
    } catch (e) {
      if (sessionEnded(e)) clear()
      else waiting.value = true
    }
  }

  async function logout() {
    const refresh = localStorage.getItem('refresh')
    try {
      if (refresh) await authApi.logout(refresh)
    } finally {
      clear()
    }
  }

  function clear() {
    accessToken.value = ''
    waiting.value = false
    user.value = null
    localStorage.removeItem('refresh')
  }

  /** 비밀번호를 바꾸면 이전 토큰이 모두 막혀서 새 토큰으로 이어 가요 */
  async function changePassword(current, next) {
    keep(await authApi.changePassword(current, next))
  }

  return { user, accessToken, isLoggedIn, login, changePassword, restore, logout, clear }
})
// endregion
