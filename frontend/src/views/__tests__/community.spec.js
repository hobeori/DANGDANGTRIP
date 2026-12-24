import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeAll, beforeEach, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http } from '@/api'
import App from '@/App.vue'
import { authGuard, routes } from '@/router'
import { useAuthStore } from '@/stores/auth'

const spot = (id, name, kind) => ({ id, name, kind, sido: '경기', sigungu: '파주시', tags: [] })
const items = [
  { order: 1, time: '10:00', place: spot(31, '마장호수', 'attraction') },
  { order: 2, time: '12:00', place: spot(32, '봉평메밀', 'restaurant') },
  { order: 3, time: '14:00', place: spot(33, '아웃팅카페', 'cafe') },
]
const dogs = [{ id: 1, name: '콩이', weight_kg: 5, size_class: 'small' }]
const author = { nickname: '콩보리맘' }
const post = (id, title) => ({
  id,
  title,
  intro: '',
  author,
  is_owner: false,
  visit_date: '2026-12-13',
  dogs,
  rating: null,
  review_count: 0,
  distance_m: 1720,
  items,
})
const pick = {
  id: 5,
  title: '갈 수 있었던 곳',
  content: '',
  author,
  dogs,
  stops: items,
  favorite: false,
}
const page = (results) => ({
  count: results.length,
  results,
  region_counts: { 수도권: 2, 서울: 0, 경기: 2, 인천: 0 },
})
const original = http.defaults.adapter
let wrapper, router, sent, replies
// 화면 파일을 미리 받아 두어 이동 결과를 바로 확인한다.
beforeAll(() => Promise.all(routes.map((r) => typeof r.component === 'function' && r.component())))
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'], now: new Date('2026-12-22T09:00:00+09:00') })
  vi.stubEnv('VITE_KAKAO_JS_KEY', '')
  sessionStorage.clear()
  localStorage.clear()
  sent = []
  replies = {
    'get /community/courses/': page([post(1, '숲길'), post(2, '강바람')]),
    'get /community/courses/1/': post(1, '숲길'),
    'get /community/recommended-courses/': page([pick]),
    'get /reviews/': page([]),
    'get /dogs/': page(dogs),
    'get /courses/': page([
      { id: 10, title: '주말 산책', visit_date: '2026-12-20', post_id: null, items },
      { id: 11, title: '공개한 산책', visit_date: '2026-12-19', post_id: 9, items },
    ]),
  }
  http.defaults.adapter = async (config) => {
    const { method, url, params, data } = config
    sent.push({ method, url, params, body: data && JSON.parse(data) })
    const reply = replies[`${method} ${url}`]
    if (!reply) throw new Error(`${method} ${url}`)
    const [status, body] = Array.isArray(reply) ? reply : [200, reply]
    const response = { config, status, data: body, headers: {} }
    if (status >= 400) throw Object.assign(new Error(status), { config, response })
    return response
  }
})
afterEach(() => {
  wrapper?.unmount()
  http.defaults.adapter = original
  vi.useRealTimers()
  vi.unstubAllEnvs()
})
async function visit(path, member = true) {
  const pinia = createPinia()
  setActivePinia(pinia)
  if (member) useAuthStore().accessToken = 'A'
  router = createRouter({ history: createMemoryHistory(), routes })
  router.beforeEach(authGuard)
  await router.push(path)
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [pinia, router] } })
  await flushPromises()
}
const here = () => router.currentRoute.value
const act = async (target, event = 'click') => {
  await target.trigger(event)
  await flushPromises()
}

it('커뮤니티는 세 묶음을 보여 주고 각각 모두 보기로 이어진다', async () => {
  await visit('/community', false)
  const sections = wrapper.findAll('.board-section')
  expect(sections.map((s) => [s.get('h2').text(), s.get('.more').attributes('href')])).toEqual([
    ['바로 담는 코스', '/community/courses'],
    ['보호자들의 추천 코스', '/community/recommended'],
    ['장소 후기', '/community/reviews'],
  ])
})

it('한 묶음을 불러오지 못해도 나머지는 보인다', async () => {
  replies['get /community/courses/'] = [503, { message: '잠깐 멈췄어요.' }]
  await visit('/community')
  expect(wrapper.get('[role=alert]').text()).toContain('잠깐 멈췄어요.')
  expect(wrapper.find('.pick-card').exists()).toBe(true)
})

it('옆 카드를 누르면 가운데로 오고, 가운데 카드만 상세를 연다', async () => {
  await visit('/community')
  const next = wrapper.findAll('.slide')[1]
  await act(next.get('a'))
  expect(wrapper.get('.slide.current strong').text()).toBe('강바람')
  expect(here().path).toBe('/community')
  await act(next.get('a'))
  expect(here().path).toBe('/community/courses/2')
})

it('목록의 조건은 주소에 남고, 바꾸면 첫 쪽부터 다시 받는다', async () => {
  await visit('/community/courses?page=2')
  expect(wrapper.get('input[value="인천"]').element.disabled).toBe(true)
  await wrapper.get('input[value="경기"]').setValue()
  await flushPromises()
  expect(here().query).toEqual({ region: '경기' })
  expect(sent.at(-1).params).toMatchObject({ region: '경기', page: 1 })
})

it('별은 비회원에게 로그인을 묻고, 저장하지 못하면 되돌린다', async () => {
  await visit('/community/recommended', false)
  await act(wrapper.get('.favorite'))
  expect(here().query.next).toBe('/community/recommended')
  wrapper.unmount()
  replies['post /community/recommended-courses/5/favorite/'] = [500, { message: '실패했어요.' }]
  await visit('/community/recommended')
  await act(wrapper.get('.favorite'))
  expect(wrapper.get('.favorite').attributes('aria-pressed')).toBe('false')
  expect(wrapper.get('.toast').text()).toContain('실패했어요.')
})

it('비회원은 고른 날짜를 가지고 로그인하고, 담지 못하면 어느 곳인지 알린다', async () => {
  await visit('/community/courses/1?date=2026-12-26', false)
  await act(wrapper.get('.copy-form'), 'submit')
  expect(here().query.next).toBe('/community/courses/1?date=2026-12-26')
  wrapper.unmount()
  replies['post /community/courses/1/copy/'] = [
    422,
    { code: 'NO_CANDIDATE', message: '문을 닫아요.', detail: { order: 3 } },
  ]
  await visit('/community/courses/1?date=2026-12-26')
  await act(wrapper.get('.copy-form'), 'submit')
  expect(sent.at(-1).body).toEqual({ visit_date: '2026-12-26' })
  expect(wrapper.get('.copy-form [role=alert]').text()).toBe('아웃팅카페 · 문을 닫아요.')
})

it('아직 공개하지 않은 지난 코스만 골라 공개한다', async () => {
  replies['post /community/courses/'] = [201, { id: 1 }]
  await visit('/community/courses/new?course=10')
  expect(wrapper.findAll('.course-choice')).toHaveLength(1)
  await wrapper.get('.dog-choice input').setValue(true)
  await act(wrapper.get('main form'), 'submit')
  const request = sent.find((r) => r.method === 'post')
  expect(request.body).toEqual({ course_id: 10, intro: '', dogs: [1] })
  expect(here().path).toBe('/community/courses/1')
})

it('추천 코스는 두 곳 이상 골라 순서를 정해 올린다', async () => {
  replies['post /community/recommended-courses/'] = [201, { id: 5 }]
  replies['get /community/recommended-courses/5/'] = pick
  await visit('/community/recommended/new')
  await wrapper.get('input[name=title]').setValue('우리 코스')
  await wrapper.get('.dog-choice input').setValue(true)
  await act(wrapper.get('.prompt-chips button'))
  await act(wrapper.get('main form'), 'submit')
  expect(sent.some((r) => r.method === 'post')).toBe(false)
  expect(wrapper.get('main p.error').text()).toBe('가 본 곳을 2곳 이상 골라 주세요.')
  await act(wrapper.get('.prompt-chips button'))
  await act(wrapper.get('button[aria-label="봉평메밀 위로"]'))
  await act(wrapper.get('main form'), 'submit')
  expect(sent.find((r) => r.method === 'post').body.places).toEqual([32, 31])
  expect(here().path).toBe('/community/recommended/5')
})

it('지난 코스에서 공개하러 가거나 공개한 글을 볼 수 있다', async () => {
  await visit('/my/courses?status=past')
  expect(wrapper.findAll('.trip-card > .link').map((a) => a.attributes('href'))).toEqual([
    '/community/courses/new?course=10',
    '/community/courses/9',
  ])
})

it('닉네임과 비밀번호를 바꾸고, 틀린 칸에 이유를 쓴다', async () => {
  replies['get /users/me/'] = { id: 1, email: 'a@example.com', nickname: '콩보리맘' }
  replies['patch /users/me/'] = { id: 1, email: 'a@example.com', nickname: '새이름' }
  replies['post /users/me/password/'] = [400, { code: 'WRONG_PASSWORD', message: '맞지 않아요.' }]
  await visit('/account')
  await wrapper.get('[name=nickname]').setValue('새이름')
  await act(wrapper.findAll('main form')[0], 'submit')
  expect(sent.at(-1).body).toEqual({ nickname: '새이름' })
  await wrapper.get('[name=current-password]').setValue('틀림')
  await wrapper.get('[name=new-password]').setValue('new-pass-5678')
  await act(wrapper.findAll('main form')[1], 'submit')
  expect(wrapper.get('#current-error').text()).toBe('맞지 않아요.')
  replies['post /users/me/password/'] = { access: 'A2', refresh: 'R2' }
  await act(wrapper.findAll('main form')[1], 'submit')
  expect(useAuthStore().accessToken).toBe('A2')
  expect(wrapper.get('[name=new-password]').element.value).toBe('')
})

it('탈퇴는 비밀번호와 확인을 거치고, 끝나면 로그아웃한 홈으로 간다', async () => {
  replies['get /users/me/'] = { id: 1, email: 'a@example.com', nickname: '콩보리맘' }
  replies['delete /users/me/'] = [204, null]
  await visit('/account')
  const form = wrapper.findAll('main form')[2]
  await form.get('input').setValue('pass-1234')
  const confirm = vi.fn(() => false)
  vi.stubGlobal('confirm', confirm)
  await act(form, 'submit')
  expect(sent.some((r) => r.method === 'delete')).toBe(false)
  confirm.mockReturnValue(true)
  await act(form, 'submit')
  expect(sent.find((r) => r.method === 'delete').body).toEqual({ current_password: 'pass-1234' })
  expect(useAuthStore().isLoggedIn).toBe(false)
  expect(here().path).toBe('/')
  vi.unstubAllGlobals()
})
