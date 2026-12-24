import { describe, it, expect, vi, beforeEach } from 'vitest'
import { AxiosError } from 'axios'

import { createHttp } from '../http'

// 진짜 서버 대신 '가짜 서버'를 끼워 넣어요. 서버가 받은 요청은 log에 기록돼요.
function makeFakeServer({ refreshOk = true, refreshDown = false, alwaysExpired = false } = {}) {
  const log = []
  const adapter = async (config) => {
    const body = typeof config.data === 'string' ? JSON.parse(config.data) : config.data
    const auth = config.headers.Authorization
    log.push(`${config.method.toUpperCase()} ${config.url} ${auth ?? ''}`.trim())
    const reply = (status, data) => {
      const response = { data, status, statusText: '', headers: {}, config, request: {} }
      if (status < 400) return response
      throw new AxiosError('fail', String(status), config, {}, response)
    }
    if (config.url === '/auth/token/refresh/') {
      if (refreshDown) return reply(503, { code: 'ERROR' })
      return body.refresh === 'r1' && refreshOk
        ? reply(200, { access: 'a2', refresh: 'r2' })
        : reply(401, { code: 'TOKEN_INVALID' })
    }
    if (auth === 'Bearer a2' && !alwaysExpired) return reply(200, { results: [] })
    if (auth === 'Bearer a1' || alwaysExpired) return reply(401, { code: 'TOKEN_EXPIRED' })
    return reply(401, { code: 'TOKEN_INVALID' })
  }
  return { adapter, log, refreshCalls: () => log.filter((l) => l.includes('token/refresh')).length }
}

function setup(serverOptions) {
  const server = makeFakeServer(serverOptions)
  const state = { access: 'a1', refresh: 'r1' }
  const onLogout = vi.fn()
  const http = createHttp({
    baseURL: '',
    adapter: server.adapter,
    onLogout,
    tokens: {
      getAccess: () => state.access,
      setAccess: (v) => (state.access = v),
      getRefresh: () => state.refresh,
      setRefresh: (v) => (state.refresh = v),
    },
  })
  return { http, server, state, onLogout }
}

describe('axios 토큰 처리', () => {
  let ctx
  beforeEach(() => {
    ctx = setup()
  })

  it('만료된 토큰이면 갱신하고 원래 요청을 다시 보내 성공한다', async () => {
    const res = await ctx.http.get('/dogs/')
    expect(res.status).toBe(200)
    expect(ctx.state).toEqual({ access: 'a2', refresh: 'r2' }) // refresh도 새것으로 바뀜(회전)
    expect(ctx.server.log).toEqual([
      'GET /dogs/ Bearer a1',
      'POST /auth/token/refresh/',
      'GET /dogs/ Bearer a2',
    ])
  })

  it('동시에 3개가 만료돼도 갱신은 한 번만 한다', async () => {
    const results = await Promise.all([
      ctx.http.get('/dogs/'),
      ctx.http.get('/dogs/'),
      ctx.http.get('/dogs/'),
    ])
    expect(results.map((r) => r.status)).toEqual([200, 200, 200])
    expect(ctx.server.refreshCalls()).toBe(1)
  })

  it('만료가 아닌 401(TOKEN_INVALID)은 갱신하지 않는다', async () => {
    ctx.state.access = 'wrong'
    await expect(ctx.http.get('/dogs/')).rejects.toMatchObject({ response: { status: 401 } })
    expect(ctx.server.refreshCalls()).toBe(0)
    expect(ctx.onLogout).not.toHaveBeenCalled()
  })

  it('skipAuthRefresh 요청은 갱신하지 않는다', async () => {
    await expect(ctx.http.get('/dogs/', { skipAuthRefresh: true })).rejects.toBeTruthy()
    expect(ctx.server.refreshCalls()).toBe(0)
  })
})

describe('갱신이 실패하면', () => {
  it('로그아웃을 한 번만 부르고 오류를 그대로 전한다', async () => {
    const ctx = setup({ refreshOk: false })
    const results = await Promise.allSettled([ctx.http.get('/dogs/'), ctx.http.get('/dogs/')])
    expect(results.every((r) => r.status === 'rejected')).toBe(true)
    expect(ctx.onLogout).toHaveBeenCalledTimes(1)
  })

  it('서버가 잠깐 쉬는 것이면 로그아웃하지 않고 그 이유를 전한다', async () => {
    const ctx = setup({ refreshDown: true })
    await expect(ctx.http.get('/dogs/')).rejects.toMatchObject({ response: { status: 503 } })
    expect(ctx.onLogout).not.toHaveBeenCalled()
    expect(ctx.state.refresh).toBe('r1')
  })

  it('access 없이 시작했으면 첫 요청 때 먼저 받아 온다', async () => {
    const ctx = setup()
    ctx.state.access = ''
    await Promise.all([ctx.http.get('/dogs/'), ctx.http.get('/dogs/')])
    expect(ctx.server.log).toEqual([
      'POST /auth/token/refresh/',
      'GET /dogs/ Bearer a2',
      'GET /dogs/ Bearer a2',
    ])
  })

  it('갱신해도 계속 만료라면 한 번만 다시 해 보고 멈춘다(무한 반복 방지)', async () => {
    const ctx = setup({ alwaysExpired: true })
    await expect(ctx.http.get('/dogs/')).rejects.toBeTruthy()
    expect(ctx.server.log.length).toBe(3) // 원래 요청 + 갱신 + 재시도, 딱 3번
  })
})
