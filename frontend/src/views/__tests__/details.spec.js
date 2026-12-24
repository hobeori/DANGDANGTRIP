import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http } from '@/api'
import { useAuthStore } from '@/stores/auth'
import App from '@/App.vue'
import KakaoMap from '@/components/map/KakaoMap.vue'
import { routes } from '@/router'

const reasons = [
  { code: 'UNKNOWN_HOURS', text: '토요일 영업시간을 확인해 주세요.' },
  { code: 'STALE_DATA', text: '자료가 2년 넘게 오래됐어요. 방문 전에 확인해 주세요.' },
]
const park = {
  id: 7,
  name: '느티공원',
  lat: 37.52,
  lng: 127.02,
  sido: '서울',
  sigungu: '성동구',
  road_address: '',
  kind: 'attraction',
  area: 'outdoor',
  source: 'kcisa',
  source_written_at: '2022-11-30',
  supplies: [],
  check: { status: 'check', badges: ['시간 미확인'], reasons },
}
const cafe = {
  ...park,
  id: 8,
  name: '테라스 카페',
  road_address: '서울특별시 성동구 서울숲길 1',
  kind: 'cafe',
  area: null,
  source: 'team_csv',
  source_written_at: '2026-12-21',
}
const course = {
  id: 2,
  title: '토요일 나들이',
  visit_date: '2026-12-26',
  items: [
    { order: 1, time: '10:00', place: { id: 7, name: '느티공원' } },
    { order: 3, time: '14:00', place: { id: 8, name: '테라스 카페' } },
  ],
}
const review = {
  id: 21,
  place: { id: 7, name: '느티공원' }, // 후기 API는 장소의 id와 이름만 준다.
  author: { nickname: '보호자' },
  dogs: [],
  dog_count: 2,
  visit_date: '2026-12-20',
  rating: 5,
  content: '그늘이 넓어요.',
  area_used: 'outdoor',
  is_owner: false,
  like_count: 4,
  liked: false,
  comment_count: 0,
}
const original = http.defaults.adapter
let wrapper, replies
beforeEach(() => {
  vi.stubEnv('VITE_KAKAO_JS_KEY', '')
  sessionStorage.clear()
  localStorage.clear()
  replies = {
    '/places/7/': park,
    '/places/7/nearby/': { results: [cafe] },
    '/shared/token/': {
      visit_date: '2026-12-26',
      items: [
        { order: 1, time: '10:00', place: park },
        { order: 3, time: '14:00', place: cafe, leg_m: 248 },
      ],
    },
    '/courses/': { count: 1, results: [course] },
    '/reviews/': { count: 1, results: [review] },
    '/reviews/21/': { ...review },
    '/reviews/21/comments/': { count: 0, results: [] },
    '/dogs/': { results: [] },
  }
  http.defaults.adapter = async (config) => {
    if (config.url === '/shared/none/') throw { response: { status: 404 } }
    if (!replies[config.url]) throw new Error(config.url)
    return { config, status: 200, data: replies[config.url] }
  }
})
afterEach(() => {
  wrapper?.unmount()
  http.defaults.adapter = original
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})
async function visit(path) {
  const pinia = createPinia()
  setActivePinia(pinia)
  useAuthStore().accessToken = 'A'
  const router = createRouter({ history: createMemoryHistory(), routes })
  await router.push(path)
  wrapper = mount(App, { global: { plugins: [pinia, router] } })
  await flushPromises()
}

it.each(['check', 'no'])(
  '장소 상세는 판정이 %s여도 배지·이유·규정 원문·출처를 쓰지 않는다',
  async (status) => {
    const raw_policy = '리드줄 착용 시 동반 가능'
    replies['/places/7/'] = {
      ...park,
      policy: { raw_policy },
      check: { status, badges: [], reasons },
    }
    await visit('/places/7?date=2026-12-26&time=12:00')
    const card = wrapper.get('main .card')
    expect(card.get('h2').text()).toBe('12월 26일 토요일 12:00')
    expect(wrapper.find('main .badge').exists()).toBe(false)
    const text = wrapper.get('main').text()
    for (const hidden of [
      ...reasons.map((item) => item.text),
      raw_policy,
      '규정 원문',
      '자료 작성',
    ])
      expect(text).not.toContain(hidden)
    expect(wrapper.get('article.place h3').text()).toBe('테라스 카페')
  },
)

it('장소 상세는 동반 구역을 한 번만 쓰고, 구역을 고르고 왔을 때만 요청한 구역을 함께 쓴다', async () => {
  await visit('/places/7?date=2026-12-26&time=12:00')
  const card = () => wrapper.get('main .card').text()
  expect(card().split('야외')).toHaveLength(2)
  expect(card()).not.toContain('요청 구역')
  wrapper.unmount()
  await visit('/places/7?date=2026-12-26&time=12:00&area=indoor')
  expect(card()).toContain('요청 구역 실내 · 동반 구역 야외')
  expect(card().split('야외')).toHaveLength(2)
})

it('장소 상세는 사진이 없으면 큰 타일 대신 종류 이름 앞에 작은 기호를 둔다', async () => {
  await visit('/places/7')
  expect(wrapper.find('.kind-tile.banner').exists()).toBe(false)
  expect(wrapper.get('.heading .kind-tile').classes()).toEqual(
    expect.arrayContaining(['attraction', 'icon']),
  )
  expect(wrapper.get('.heading').text()).toContain('여행지 · 서울 성동구')
})

it.each(['/reviews', '/reviews/21'])(
  '%s는 사진이 없는 장소의 자리를 타일로 채우지 않는다',
  async (path) => {
    await visit(path)
    expect(wrapper.get('.review-card h3').text()).toBe('느티공원')
    expect(wrapper.find('.review-card .kind-tile').exists()).toBe(false)
  },
)

it('공유 코스는 저장한 코스와 같은 시간표로 구역과 주소를 보여 준다', async () => {
  await visit('/shared/token')
  expect(wrapper.get('main h2').text()).toBe('12월 26일 토요일 나들이')
  const [first, second] = wrapper.findAll('.route > li')
  expect(first.get('time').text()).toBe('10:00')
  expect(first.get('.pin').text()).toBe('1')
  expect(first.text()).toContain('야외 · 서울 성동구')
  expect(wrapper.text()).not.toMatch(/한국문화정보원|한국관광공사|기상청|자료 작성|2022-11-30/)
  expect(second.get('.pin').text()).toBe('3')
  expect(second.text()).toContain('구역 미확인 · 서울특별시 성동구 서울숲길 1')
  expect(second.get('h3 a').attributes('href')).toBe('/places/8?date=2026-12-26&time=14:00')
  const map = wrapper.getComponent(KakaoMap)
  await second.trigger('mouseenter')
  expect(map.props('hovered')).toBe(8)
  await second.get('button').trigger('click')
  expect(map.props('selected')).toBe(8)
  expect(second.get('button').attributes('aria-pressed')).toBe('true')
})

it('내 코스는 날짜를 읽기 쉽게 쓰고 들르는 곳의 종류를 순서대로 겹쳐 둔다', async () => {
  await visit('/my/courses')
  const card = wrapper.get('.trip-card')
  expect(card.get('time').text()).toBe('12월 26일 토요일')
  expect(card.get('time').attributes('datetime')).toBe('2026-12-26')
  expect(card.get('h2 a').text()).toBe('토요일 나들이')
  const fan = card.get('.photo-fan')
  expect(fan.attributes('aria-hidden')).toBe('true')
  const tiles = fan.findAll('.kind-tile')
  expect(tiles.map((tile) => ['attraction', 'cafe'].find((k) => tile.classes(k)))).toEqual([
    'attraction',
    'cafe',
  ])
  expect(tiles.map((tile) => tile.element.style.getPropertyValue('--o'))).toEqual(['-0.5', '0.5'])
})

it('후기 카드의 방문일을 읽기 쉽게 쓴다', async () => {
  await visit('/reviews')
  expect(wrapper.get('.review-card').text()).toContain('12월 20일 일요일 방문')
})

it.each([
  '/places/7',
  '/shared/token',
  '/shared/none',
  '/my/courses',
  '/my/courses?empty',
  '/reviews',
  '/reviews/new',
  '/reviews/21',
])('%s의 링크에 장식용 화살표를 붙이지 않는다', async (path) => {
  if (path.endsWith('empty')) replies['/courses/'] = { count: 0, results: [] }
  await visit(path)
  const links = wrapper.findAll('main a').map((link) => link.text())
  expect(links.length).toBeGreaterThan(0)
  expect(links.filter((text) => /[→↗]/.test(text))).toEqual([])
})

it('좋아요를 누르면 점 여덟 개가 퍼지고 취소하거나 실패하면 퍼지지 않는다', async () => {
  await visit('/reviews/21')
  const button = wrapper.get('button[aria-pressed]')
  const dots = () => button.findAll('.burst i').length
  const answer = (reply) => {
    http.defaults.adapter = reply
    return button.trigger('click').then(flushPromises)
  }
  expect(dots()).toBe(0)
  await answer(async () => ({ status: 201, data: { like_count: 5 } }))
  expect(dots()).toBe(8)
  await answer(async () => ({ status: 204 }))
  expect(dots()).toBe(0)
  await answer(() => Promise.reject(new Error('offline')))
  expect(dots()).toBe(0)
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  await answer(async () => ({ status: 201, data: { like_count: 5 } }))
  expect(button.attributes('aria-pressed')).toBe('true')
  expect(dots()).toBe(0)
})

it('없는 장소와 잘못된 공유 주소는 이유를 알리고, 잠깐의 실패는 다시 불러올 수 있다', async () => {
  await visit('/shared/none')
  expect(wrapper.get('main [role=alert]').text()).toContain('공유가 해제됐거나')
  wrapper.unmount()
  delete replies['/places/7/']
  await visit('/places/7')
  replies['/places/7/'] = park
  await wrapper.get('main .error button').trigger('click')
  await flushPromises()
  expect(wrapper.get('h1').text()).toBe(park.name)
  expect(document.title).toBe(park.name + ' · 댕댕트립')
  expect(wrapper.get('a.directions').attributes('href')).toContain('map.kakao.com/link/to/')
})

it('이미 후기를 쓴 장소는 내 후기로 이어진다', async () => {
  replies['/courses/'] = {
    count: 1,
    results: [
      {
        ...course,
        items: course.items.map((i) => ({ ...i, review_id: i.order === 1 ? 21 : null })),
      },
    ],
  }
  await visit('/my/courses?status=past')
  const links = wrapper.findAll('.course-stops a')
  expect(links.map((a) => a.text())).toEqual([
    '후기 씀',
    ...course.items.slice(1).map(() => '후기 쓰기'),
  ])
  expect(links[0].attributes('href')).toBe('/reviews/21')
})

it('쓰던 후기는 다른 화면에 다녀와도 남고, 새로 쓰거나 로그아웃하면 지운다', async () => {
  const path = '/reviews/new?place=7'
  const text = () => wrapper.get('[name=content]').element.value
  await visit(path)
  await wrapper.get('[name=content]').setValue('산책하기 좋았어요')
  wrapper.unmount()
  await visit(path)
  expect(text()).toBe('산책하기 좋았어요')
  expect(wrapper.get('.review-form .note').text()).toContain('이어서')
  await wrapper.get('.review-form .note button').trigger('click')
  expect(text()).toBe('')
  wrapper.unmount()
  await visit(path)
  expect(text()).toBe('')
  await wrapper.get('[name=content]').setValue('다시 씀')
  await wrapper.get('.user-actions button').trigger('click')
  await flushPromises()
  expect(sessionStorage.getItem('reviewDrafts')).toBeNull()
})

it('후기에 빠진 칸이 있으면 무엇인지 알리고 그 칸으로 간다', async () => {
  replies['/dogs/'] = { results: [{ id: 1, name: '콩이', weight_kg: 5, size_class: 'small' }] }
  await visit('/reviews/new?place=7')
  const hint = () => wrapper.get('.review-form p[role=alert]').text()
  expect(hint()).toBe('')
  await wrapper.get('.review-form').trigger('submit')
  expect(hint()).toBe('함께 간 강아지를 골라 주세요.')
  expect(wrapper.get('fieldset[data-gap]').attributes('data-gap')).toBe(hint())
  await wrapper.get('[name=dogs]').setValue(true)
  expect(hint()).toBe('이용 구역을 골라 주세요.')
  expect(wrapper.findAll('[data-gap]')).toHaveLength(1)
  await wrapper.get('[name=area]').setValue()
  await wrapper.get('[name=rating][value="4"]').setValue()
  expect(hint()).toBe('방문 후기를 적어 주세요.')
})
