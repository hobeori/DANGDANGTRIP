import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http } from '@/api'
import App from '@/App.vue'
import KakaoMap from '@/components/map/KakaoMap.vue'
import { routes } from '@/router'

const park = {
  id: 7,
  name: '느티공원',
  lat: 37.52,
  lng: 127.02,
  sido: '서울',
  sigungu: '성동구',
  kind: 'attraction',
  area: null,
  source: 'kcisa',
  source_written_at: '2022-11-30',
  check: {
    status: 'check',
    badges: ['시간 미확인', '구역 미확인'],
    reasons: [
      { code: 'HOURS_UNKNOWN', text: '수요일 영업시간을 확인해 주세요.' },
      { code: 'STALE_DATA', text: '자료가 2년 넘게 오래됐어요. 방문 전에 확인해 주세요.' },
    ],
  },
}
const cafe = {
  ...park,
  id: 8,
  name: '테라스 카페',
  kind: 'cafe',
  area: 'outdoor',
  check: { status: 'ok', badges: [], reasons: [] },
}
const original = http.defaults.adapter
const kindChoices = () => wrapper.findAll('.map-tools label')
const pickKind = (kind) => wrapper.get(`.map-tools input[value=${kind}]`).setValue()
let wrapper, router, count, asked
beforeEach(async () => {
  vi.stubEnv('VITE_KAKAO_JS_KEY', '')
  sessionStorage.clear()
  localStorage.clear()
  count = 8295
  asked = []
  http.defaults.adapter = async (config) => {
    if (config.url === '/places/') asked.push(config.params)
    return { config, status: 200, data: { results: [park, cafe], count } }
  }
  const pinia = createPinia()
  setActivePinia(pinia)
  router = createRouter({ history: createMemoryHistory(), routes })
  await router.push('/places')
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [pinia, router] } })
  await flushPromises()
})
afterEach(() => {
  wrapper.unmount()
  http.defaults.adapter = original
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

it('장소 줄은 지도 핀과 같은 종류 아이콘과 이름·종류·지역만 보여 준다', async () => {
  const [first, second] = wrapper.findAll('.results article')
  expect(first.find('.pin').exists()).toBe(false)
  expect(first.find('.kind-tile.icon.attraction').exists()).toBe(true)
  expect(second.find('.kind-tile.icon.cafe').exists()).toBe(true)
  expect(first.text()).toBe('느티공원 여행지 · 서울 성동구상세 보기')
  expect(second.text()).toBe('테라스 카페 카페 · 서울 성동구상세 보기')
  expect(wrapper.getComponent(KakaoMap).props('icons')).toBe(true)
  expect(wrapper.find('.results :is(.place-photo, .kind-tile.sm)').exists()).toBe(false)
  expect(first.get('a').text()).toBe('상세 보기')
  expect(first.get('a').attributes('href')).toContain('/places/7')
  const name = first.get('h3 button')
  expect(name.text()).toBe('느티공원')
  await name.trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.query.selected).toBe('7')
  expect(name.attributes('aria-pressed')).toBe('true')
  expect(wrapper.get('.map-selection').text()).toBe('느티공원상세 보기')
  expect(wrapper.get('.map-selection a').text()).toBe('상세 보기')
})

it('목록 줄에 커서나 포커스가 있는 동안 지도에 같은 장소를 알린다', async () => {
  const map = wrapper.getComponent(KakaoMap)
  const row = wrapper.findAll('.results article')[1]
  await row.trigger('mouseenter')
  expect(map.props('hovered')).toBe(8)
  await row.trigger('mouseleave')
  expect(map.props('hovered')).toBeUndefined()
  await row.get('a').trigger('focusin')
  expect(map.props('hovered')).toBe(8)
  await row.get('a').trigger('focusout')
  expect(map.props('hovered')).toBeUndefined()
})

it('결과 수는 바로 맞는 값을 쓰고 수가 바뀌었을 때만 한 번 튄다', async () => {
  const status = wrapper.get('.search-layout p[aria-live]')
  expect(status.text()).toBe('검색 결과 8,295곳')
  expect(status.find('.count-pop').exists()).toBe(false)
  count = 12
  await router.push('/places?q=느티')
  await flushPromises()
  expect(status.text()).toBe('검색 결과 12곳')
  expect(status.get('.count-pop').text()).toBe('12')
  await router.push('/places?q=느티공')
  await flushPromises()
  expect(status.text()).toBe('검색 결과 12곳')
  expect(status.find('.count-pop').exists()).toBe(false)
})

it('검색은 이름 한 칸으로 하고 지역은 필터에서, 종류는 지도 위에서 고른다', async () => {
  expect(wrapper.text()).not.toContain('검색 조건')
  const field = wrapper.get('input[type=search]')
  expect(field.attributes('placeholder')).toBe('이름, 동네, 종류로 검색')
  const toggle = wrapper.get('.search-field + .filter-toggle')
  expect(toggle.text()).toBe('필터')
  expect(toggle.attributes('aria-expanded')).toBe('false')
  expect(wrapper.find('.filters').exists()).toBe(false)
  await toggle.trigger('click')
  expect(toggle.attributes('aria-expanded')).toBe('true')
  const panel = wrapper.get('.filters')
  expect(panel.findAll('legend, label:has(select)').map((el) => el.text().slice(0, 5))).toEqual([
    '지역',
    '시·군·구',
  ])
  expect(kindChoices().map((el) => el.text())).toEqual(['전체', '여행지', '식당', '카페'])
  expect(panel.findAll('input:not([type=radio])')).toHaveLength(0)
  expect(asked.at(-1)).toEqual({ q: '', sido: '', sigungu: '', kind: '', bounds: '', page: 1 })
})

it('필터는 고르는 대로 적어 둔 이름과 함께 적용하고 고른 수를 버튼에 적는다', async () => {
  const toggle = wrapper.get('.filter-toggle')
  await wrapper.get('input[type=search]').setValue('공원')
  await toggle.trigger('click')
  await wrapper.get('input[name=sido][value="경기"]').setValue()
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({ q: '공원', sido: '경기' })
  expect(asked.at(-1)).toMatchObject({ q: '공원', sido: '경기', sigungu: '', kind: '' })
  expect(wrapper.findAll('.filters optgroup').map((el) => el.attributes('label'))).toEqual(['경기'])
  await wrapper.get('select[name=sigungu]').setValue('경기 수원시')
  await pickKind('cafe')
  await flushPromises()
  expect(asked.at(-1)).toMatchObject({ sido: '경기', sigungu: '수원시', kind: 'cafe' })
  expect(toggle.text()).toBe('필터 2개 적용')
  // 지역을 바꾸면 그 지역에 없는 시·군·구는 함께 풀린다.
  await wrapper.get('input[name=sido][value="인천"]').setValue()
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({ q: '공원', sido: '인천', kind: 'cafe' })
})

it('수도권 전체에서도 시·군·구를 고르면 그 지역까지 함께 정한다', async () => {
  await wrapper.get('.filter-toggle').trigger('click')
  expect(wrapper.findAll('.filters optgroup').map((el) => el.attributes('label'))).toEqual([
    '서울',
    '경기',
    '인천',
  ])
  await wrapper.get('select[name=sigungu]').setValue('인천 중구')
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({ sido: '인천', sigungu: '중구' })
  expect(wrapper.get('input[name=sido][value="인천"]').element.checked).toBe(true)
})

it('Esc로 필터를 닫으면 포커스를 필터 버튼으로 돌려준다', async () => {
  const toggle = wrapper.get('.filter-toggle')
  await toggle.trigger('click')
  const choice = wrapper.get('input[name=sido][value="경기"]')
  choice.element.focus()
  await choice.trigger('keydown', { key: 'Escape' })
  expect(toggle.attributes('aria-expanded')).toBe('false')
  expect(document.activeElement).toBe(toggle.element)
})

it('주소에 남은 필터를 새로고침 뒤에도 잇고, 결과가 없으면 푸는 방법을 알린다', async () => {
  count = 0
  await router.push('/places?q=느티&date=2026-12-24&status=ok')
  await flushPromises()
  // 없앤 조건이 주소에 남아 있어도 검색에 쓰지 않는다.
  expect(asked.at(-1)).toEqual({ q: '느티', sido: '', sigungu: '', kind: '', bounds: '', page: 1 })
  const note = () => wrapper.get('.search-layout .note').text()
  expect(note()).toBe('조건에 맞는 장소가 없어요. 검색어 지우기')
  await router.push('/places?sido=서울&kind=cafe')
  await flushPromises()
  expect(wrapper.get('.filter-count').text()).toContain('1')
  expect(note()).toBe('조건에 맞는 장소가 없어요. 필터 모두 해제하기')
  await wrapper.get('.search-layout .note button').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.fullPath).toBe('/places')
  expect(wrapper.find('.filter-count').exists()).toBe(false)
  // 종류만 골랐을 때도 푸는 버튼은 검색어가 아니라 필터를 가리킨다.
  await router.push('/places?kind=cafe')
  await flushPromises()
  expect(note()).toBe('조건에 맞는 장소가 없어요. 필터 모두 해제하기')
})

it('초기화하면 검색어를 바로 비우고 적어 둔 낱말만 흩어진다', async () => {
  const field = wrapper.get('input[type=search]')
  await wrapper.get('.filter-toggle').trigger('click')
  const reset = wrapper.get('.filters .link')
  await reset.trigger('click')
  expect(wrapper.find('.dissolve').exists()).toBe(false)
  await field.setValue('양재 시민의 숲')
  await reset.trigger('click')
  expect(field.element.value).toBe('')
  const ghost = wrapper.get('.dissolve')
  expect(ghost.attributes('aria-hidden')).toBe('true')
  const words = ghost.findAll('span')
  expect(words.map((word) => word.text())).toEqual(['양재', '시민의', '숲'])
  await words.at(-1).trigger('animationend')
  expect(wrapper.find('.dissolve').exists()).toBe(false)
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  await field.setValue('숲')
  await reset.trigger('click')
  expect(field.element.value).toBe('')
  expect(wrapper.find('.dissolve').exists()).toBe(false)
})

it('지도를 움직이면 지역 필터만 풀고 이름·종류와 함께 찾는다', async () => {
  await router.push('/places?q=느티&sido=서울&sigungu=성동구&kind=cafe&page=3&selected=7')
  await flushPromises()
  const scroll = vi.fn()
  document.getElementById('place-7').scrollIntoView = scroll
  const map = wrapper.getComponent(KakaoMap)
  const bounds = '37.50000,127.00000,37.60000,127.10000'
  count = 5
  map.vm.$emit('search-area', bounds)
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({
    q: '느티',
    kind: 'cafe',
    bounds,
    selected: '7',
  })
  expect(asked.at(-1)).toEqual({ q: '느티', sido: '', sigungu: '', kind: 'cafe', bounds, page: 1 })
  expect(map.props('area')).toBe(bounds)
  expect(scroll).not.toHaveBeenCalled()
  expect(wrapper.get('.search-count').text()).toBe('지도 범위 안 5곳 지도 범위 해제')
  // 종류를 바꿔도 범위는 이어지고, 지역을 고르면 지역이 범위를 대신한다.
  await wrapper.get('.filter-toggle').trigger('click')
  await pickKind('attraction')
  await flushPromises()
  expect(asked.at(-1)).toMatchObject({ kind: 'attraction', bounds })
  await wrapper.get('input[name=sido][value="인천"]').setValue()
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({ q: '느티', sido: '인천', kind: 'attraction' })
})

it('지도 범위에 장소가 없으면 옮겨 보라고 알리고 범위만 풀 수 있다', async () => {
  count = 0
  await router.push('/places?kind=cafe&bounds=37.5,127,37.6,127.1')
  await flushPromises()
  expect(wrapper.get('.search-layout .note').text()).toBe(
    '조건에 맞는 장소가 없어요. 지도를 옮기거나 넓혀 보세요.',
  )
  await wrapper.get('.search-count button').trigger('click')
  await flushPromises()
  expect(router.currentRoute.value.query).toEqual({ kind: 'cafe' })
  expect(wrapper.find('.search-count button').exists()).toBe(false)
})

it('고른 장소는 결과에서 빠져도 지도에 보이는 동안 남고, 벗어나면 사라진다', async () => {
  await router.push('/places?selected=7')
  await flushPromises()
  const map = wrapper.getComponent(KakaoMap)
  const respond = http.defaults.adapter
  http.defaults.adapter = async (config) =>
    config.url === '/places/'
      ? { config, status: 200, data: { results: [cafe], count: 40 } }
      : respond(config)
  map.vm.$emit('search-area', '37.50000,127.00000,37.60000,127.10000')
  await flushPromises()
  expect(wrapper.get('.map-selection').text()).toContain('느티공원')
  expect(map.props('markers').map((p) => p.id)).toEqual([8, 7])
  expect(wrapper.findAll('.results article')).toHaveLength(1)
  map.vm.$emit('search-area', '37.60000,127.00000,37.70000,127.10000')
  await flushPromises()
  expect(router.currentRoute.value.query.selected).toBeUndefined()
  expect(wrapper.find('.map-selection').exists()).toBe(false)
  expect(map.props('markers').map((p) => p.id)).toEqual([8])
})

it('종류 버튼은 키보드로 목록보다 먼저 고를 수 있다', () => {
  const [kindInput, row] = [wrapper.get('.map-tools input'), wrapper.get('.results button')]
  const order = kindInput.element.compareDocumentPosition(row.element)
  expect(order & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})
