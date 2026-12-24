import { http } from './index'

// region: api_auth
const NO_REFRESH = { skipAuthRefresh: true } // 로그인·갱신 요청은 '토큰 만료 → 갱신' 규칙에서 빼요

export const authApi = {
  signup: (body) => http.post('/auth/signup/', body, NO_REFRESH).then((r) => r.data),
  login: (email, password) =>
    http.post('/auth/login/', { email, password }, NO_REFRESH).then((r) => r.data),
  refresh: (refresh) =>
    http.post('/auth/token/refresh/', { refresh }, NO_REFRESH).then((r) => r.data),
  logout: (refresh) => http.post('/auth/logout/', { refresh }, NO_REFRESH),
  me: () => http.get('/users/me/').then((r) => r.data),
  rename: (nickname) => http.patch('/users/me/', { nickname }).then((r) => r.data),
  changePassword: (current_password, password) =>
    http.post('/users/me/password/', { current_password, password }).then((r) => r.data),
  withdraw: (current_password) => http.delete('/users/me/', { data: { current_password } }),
}
// endregion
