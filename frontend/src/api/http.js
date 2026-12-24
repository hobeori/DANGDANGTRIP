import axios from 'axios'

// region: http_factory
/** 서버가 이 로그인을 더는 받아 주지 않을 때만 참. 인터넷이 끊기거나 서버가 쉬는 것은 로그아웃할 이유가 아니에요. */
export const sessionEnded = (error) => [400, 401].includes(error.response?.status)

/** 탭을 여러 개 열어도 갱신은 한 탭씩 해요. 차례가 오면 앞 탭이 새로 받아 둔 refresh를 읽어요. */
export const oneTabAtATime = (task) =>
  navigator.locks ? navigator.locks.request('token-refresh', task) : task()

/**
 * 토큰을 붙이고, 만료되면 '딱 한 번' 갱신해서 원래 요청을 다시 보내는 axios를 만들어요.
 * tokens: 토큰을 어디에 두는지는 바깥에서 정해요 → 테스트하기 쉬워져요.
 */
export function createHttp({ baseURL, tokens, onLogout, adapter }) {
  const http = axios.create({ baseURL, adapter })
  const bare = axios.create({ baseURL, adapter }) // 인터셉터가 없는 통로 (갱신 요청 전용)
  let refreshing = null // 갱신이 진행 중이면 그 '약속(Promise)'을 모두가 같이 기다려요

  async function refreshTokens() {
    const refresh = tokens.getRefresh()
    if (!refresh) throw new Error('refresh 토큰이 없어요')
    const { data } = await bare.post('/auth/token/refresh/', { refresh })
    tokens.setAccess(data.access)
    tokens.setRefresh(data.refresh) // refresh도 새로 받아요 (회전)
  }

  // 동시에 여러 요청이 만료돼도 갱신은 한 번
  function renew() {
    refreshing ??= oneTabAtATime(refreshTokens)
      .catch((e) => {
        if (sessionEnded(e) || !tokens.getRefresh()) onLogout() // 로그인이 끝났을 때만 (한 번만)
        throw e
      })
      .finally(() => {
        refreshing = null
      })
    return refreshing
  }

  http.interceptors.request.use(async (config) => {
    // 새로고침할 때 서버에 닿지 못했으면 access 없이 시작해요. 다음 요청 때 먼저 받아 와요.
    if (!tokens.getAccess() && tokens.getRefresh() && !config.skipAuthRefresh) await renew()
    const access = tokens.getAccess()
    if (access) config.headers.Authorization = `Bearer ${access}`
    return config
  })

  http.interceptors.response.use(
    (res) => res,
    async (error) => {
      const { response, config } = error
      const expired = response?.status === 401 && response.data?.code === 'TOKEN_EXPIRED'
      if (!expired || config._retried || config.skipAuthRefresh) throw error

      config._retried = true // 무한 반복 방지: 한 요청당 한 번만 다시 해 봐요
      try {
        await renew()
      } catch (e) {
        throw sessionEnded(e) ? error : e
      }
      return http(config) // 새 토큰으로 원래 요청 다시
    },
  )
  return http
}
// endregion
