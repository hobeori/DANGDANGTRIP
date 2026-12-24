import { describe, it, expect, vi, beforeEach } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

import { authApi } from '@/api/auth'

import { useAuthStore } from '../auth'

vi.mock('@/api/auth', () => ({
  authApi: {
    login: vi.fn(),
    refresh: vi.fn(),
    me: vi.fn(),
    logout: vi.fn(),
    changePassword: vi.fn(),
  },
}))

describe('auth 스토어', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    vi.clearAllMocks()
  })

  it('로그인하면 access는 메모리에, refresh는 localStorage에 둔다', async () => {
    authApi.login.mockResolvedValue({
      access: 'A',
      refresh: 'R',
      user: { id: 7, nickname: '콩보리맘' },
    })
    const auth = useAuthStore()
    await auth.login('jihyun@example.com', 'pw')
    expect(auth.isLoggedIn).toBe(true)
    expect(auth.accessToken).toBe('A')
    expect(localStorage.getItem('refresh')).toBe('R')
    expect(localStorage.getItem('access')).toBeNull() // access는 저장소에 두지 않아요
  })

  it('새로고침 뒤 restore: 저장된 refresh로 access를 다시 받는다', async () => {
    localStorage.setItem('refresh', 'R1')
    authApi.refresh.mockResolvedValue({ access: 'A2', refresh: 'R2' })
    authApi.me.mockResolvedValue({ id: 7, nickname: '콩보리맘', email: 'x' })
    const auth = useAuthStore()
    await auth.restore()
    expect(authApi.refresh).toHaveBeenCalledWith('R1')
    expect(auth.isLoggedIn).toBe(true)
    expect(localStorage.getItem('refresh')).toBe('R2')
  })

  it('refresh가 없으면 아무것도 하지 않는다', async () => {
    const auth = useAuthStore()
    await auth.restore()
    expect(authApi.refresh).not.toHaveBeenCalled()
    expect(auth.isLoggedIn).toBe(false)
  })

  it('서버가 받아 주지 않는 로그인이면 깨끗이 비운다', async () => {
    localStorage.setItem('refresh', 'old')
    authApi.refresh.mockRejectedValue({ response: { status: 401 } })
    const auth = useAuthStore()
    await auth.restore()
    expect(auth.isLoggedIn).toBe(false)
    expect(localStorage.getItem('refresh')).toBeNull()
  })

  it.each([[new Error('Network Error')], [{ response: { status: 503 } }]])(
    '인터넷이 끊기거나 서버가 쉬는 동안 새로고침해도 로그인을 유지한다',
    async (failure) => {
      localStorage.setItem('refresh', 'R1')
      authApi.refresh.mockRejectedValue(failure)
      const auth = useAuthStore()
      await auth.restore()
      expect(auth.isLoggedIn).toBe(true)
      expect(localStorage.getItem('refresh')).toBe('R1')
      auth.clear()
      expect(auth.isLoggedIn).toBe(false)
    },
  )

  it('비밀번호를 바꾸면 새 토큰으로 이어 간다', async () => {
    authApi.changePassword.mockResolvedValue({ access: 'A3', refresh: 'R3' })
    const auth = useAuthStore()
    await auth.changePassword('old', 'new')
    expect(auth.accessToken).toBe('A3')
    expect(localStorage.getItem('refresh')).toBe('R3')
  })

  it('서버 로그아웃이 실패해도 내 쪽은 비운다', async () => {
    localStorage.setItem('refresh', 'R')
    authApi.logout.mockRejectedValue(new Error('network'))
    const auth = useAuthStore()
    auth.accessToken = 'A'
    await expect(auth.logout()).rejects.toThrow('network')
    expect(auth.isLoggedIn).toBe(false)
    expect(localStorage.getItem('refresh')).toBeNull()
  })
})
