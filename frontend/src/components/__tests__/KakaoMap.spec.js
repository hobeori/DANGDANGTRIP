import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, it, expect, vi } from 'vitest'
import KakaoMap from '@/components/map/KakaoMap.vue'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

it('일정 지도에서 마커와 행의 선택을 동기화하고 연결선과 구간 거리를 함께 갱신한다', async () => {
  const overlays = [],
    lines = []
  const center = vi.fn()
  class Overlay {
    constructor(options) {
      Object.assign(this, options)
      overlays.push(this)
    }
    setMap(map) {
      this.map = map
    }
    setZIndex(value) {
      this.zIndex = value
    }
  }
  class Line {
    constructor(options) {
      Object.assign(this, options)
      lines.push(this)
    }
    setMap(map) {
      this.map = map
    }
  }
  let scale = 1
  const event = { addListener: vi.fn(), removeListener: vi.fn() }
  const maps = {
    event,
    Map: class {
      getProjection() {
        return {
          containerPointFromCoords: (point) => ({
            x: (point.lng - 127) * 1000 * scale,
            y: (point.lat - 37) * 1000 * scale,
          }),
        }
      }
      setBounds() {}
      setCenter(p) {
        center(p)
      }
      getBounds() {
        return { contain: () => false }
      }
    },
    LatLng: class {
      constructor(lat, lng) {
        Object.assign(this, { lat, lng })
      }
    },
    LatLngBounds: class {
      extend() {}
    },
    CustomOverlay: Overlay,
    Polyline: Line,
  }
  vi.stubGlobal('kakao', { maps })
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    },
  )
  const markers = [
    { id: 3, name: '공원', lat: 37.52, lng: 127.02, order: 1 },
    { id: 8, name: '카페', lat: 37.523, lng: 127.024, order: 3, leg_m: 485 },
  ]
  const wrapper = mount(KakaoMap, { props: { markers, course: true } })
  await flushPromises()
  const pins = overlays.filter((x) => x.content.tagName === 'BUTTON')
  expect(pins.map((p) => p.content.textContent)).toEqual(['1', '3'])
  expect(pins.map((p) => p.content.dataset.side)).toEqual(['left', 'right'])
  scale = 20
  const [, type, layout] = event.addListener.mock.calls[0]
  expect(type).toBe('idle')
  layout()
  expect(pins.every((p) => !p.content.dataset.side)).toBe(true)
  pins[1].content.click()
  expect(wrapper.emitted('select')).toEqual([[8]])
  await wrapper.setProps({ selected: 8 })
  expect(pins[1].content.getAttribute('aria-pressed')).toBe('true')
  expect(center).toHaveBeenCalledWith(pins[1].position)
  await wrapper.setProps({ hovered: 3 })
  expect(pins.map((p) => p.content.classList.contains('lift'))).toEqual([true, false])
  await wrapper.setProps({ hovered: undefined })
  expect(pins.some((p) => p.content.classList.contains('lift'))).toBe(false)
  expect(lines[0].path).toHaveLength(2)
  expect(overlays).toHaveLength(2)
  expect(wrapper.get('.map-distance').text()).toContain('1 → 3')
  expect(wrapper.get('.map-distance').text()).toContain('485m')
  expect(wrapper.find('.map-canvas .map-distance').exists()).toBe(false)
  await wrapper.setProps({ markers: [markers[0], { ...markers[1], id: 9, leg_m: 1200 }] })
  expect(wrapper.get('.map-distance').text()).toContain('1.2km')
  expect(overlays).toHaveLength(3)
  expect(pins[0].map).not.toBeNull()
  // 처음 그린 번호는 그대로 두고 바뀐 자리의 번호만 새로 찍는다.
  expect(overlays.map((o) => o.content.classList.contains('pop'))).toEqual([false, false, true])
  const lunch = { id: 5, name: '식당', lat: 37.522, lng: 127.022, order: 2, leg_m: 250 }
  await wrapper.setProps({ markers: [markers[0], lunch, markers[1]] })
  const firstLeg = lines.at(-2)
  const lastLeg = lines.at(-1)
  expect(firstLeg.path[0]).toBe(pins[0].position)
  await wrapper.setProps({ markers: [markers[0], lunch, { ...markers[1], id: 10 }] })
  expect(firstLeg.map).not.toBeNull()
  expect(lastLeg.map).toBeNull()
  expect(overlays).toHaveLength(6)
  const cafeLeg = lines.at(-1)
  await wrapper.setProps({ markers: [markers[0], { ...lunch, id: 11 }, { ...markers[1], id: 10 }] })
  expect(firstLeg.map).toBeNull()
  expect(cafeLeg.map).toBeNull()
  expect(overlays).toHaveLength(7)
  expect(lines.filter((line) => line.map)).toHaveLength(2)
  await wrapper.setProps({ markers: [markers[0]] })
  expect(wrapper.find('.map-distance').exists()).toBe(false)
  expect(lines[0].map).toBeNull()
  expect(pins[1].map).toBeNull()
  wrapper.unmount()
  expect(event.removeListener).toHaveBeenCalledWith(expect.anything(), 'idle', layout)
})

it('방금 받은 추천은 번호와 연결선을 순서대로 그리고 끝나면 실제 좌표에 놓는다', async () => {
  const lines = [],
    overlays = [],
    frames = []
  class Overlay {
    constructor(options) {
      Object.assign(this, options)
      overlays.push(this)
    }
    setMap() {}
  }
  class Line {
    constructor(options) {
      Object.assign(this, options)
      lines.push(this)
    }
    getMap() {
      return this.map
    }
    setMap(map) {
      this.map = map
    }
    setPath(path) {
      this.path = path
    }
  }
  vi.stubGlobal('kakao', {
    maps: {
      event: { addListener() {}, removeListener() {} },
      Map: class {
        getProjection() {
          return { containerPointFromCoords: ({ lat, lng }) => ({ x: lng * 1e5, y: lat * 1e5 }) }
        }
        setBounds() {}
        getBounds() {
          return { contain: () => true }
        }
      },
      LatLng: class {
        constructor(lat, lng) {
          Object.assign(this, { lat, lng })
        }
      },
      LatLngBounds: class {
        extend() {}
      },
      CustomOverlay: Overlay,
      Polyline: Line,
    },
  })
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    },
  )
  vi.stubGlobal('requestAnimationFrame', (step) => frames.push(step))
  vi.spyOn(performance, 'now').mockReturnValue(0)
  const markers = [
    { id: 1, name: '공원', lat: 37.5, lng: 127, order: 1 },
    { id: 2, name: '식당', lat: 37.6, lng: 127.1, order: 2, leg_m: 400 },
    { id: 3, name: '카페', lat: 37.7, lng: 127.2, order: 3, leg_m: 300 },
  ]
  const wrapper = mount(KakaoMap, { props: { markers, course: true, fresh: true } })
  await flushPromises()
  expect(wrapper.classes()).toContain('opening')
  expect(overlays.map((o) => o.content.classList.contains('pop'))).toEqual([true, true, true])
  expect(overlays.map((o) => o.content.style.getPropertyValue('--i'))).toEqual(['0', '1', '2'])
  expect(lines.map((line) => line.path[1])).toEqual([lines[0].path[0], lines[1].path[0]])
  const run = (time) => frames.splice(0).forEach((step) => step(time))
  run(250)
  expect(lines[0].path[1].lat).toBeGreaterThan(37.5)
  expect(lines[0].path[1].lat).toBeLessThan(37.6)
  expect(lines[1].path[1].lat).toBe(37.6)
  run(5000)
  expect(lines.map((line) => line.path[1].lat)).toEqual([37.6, 37.7])
  expect(frames).toHaveLength(0)
  wrapper.unmount()
})

it('SDK 로드 오류 시 목록으로 선택할 수 있고 다시 연결을 시도한다', async () => {
  vi.stubEnv('VITE_KAKAO_JS_KEY', 'test')
  const markers = [{ id: 10, name: '공원', lat: 37.5, lng: 127 }]
  const wrapper = mount(KakaoMap, { props: { markers } })
  const sdk = () => document.querySelector('script[src*="dapi.kakao.com"]')
  try {
    sdk().dispatchEvent(new Event('error'))
    await flushPromises()
    expect(sdk()).toBeNull()
    await wrapper.get('.map-index button').trigger('click')
    expect(wrapper.emitted('select')).toEqual([[10]])
    await wrapper.get('.retry-sdk').trigger('click')
    expect(sdk()).not.toBeNull()
    sdk().dispatchEvent(new Event('error'))
    await flushPromises()
    expect(wrapper.find('.retry-sdk').exists()).toBe(true)
  } finally {
    wrapper.unmount()
    vi.unstubAllEnvs()
    sdk()?.remove()
  }
})

it('사람이 지도를 움직이고 멈추면 보이는 범위를 한 번 알리고, 보던 자리를 지킨다', async () => {
  vi.useFakeTimers()
  const framed = vi.fn(),
    listeners = {}
  const centered = vi.fn()
  let resize
  class LatLng {
    constructor(lat, lng) {
      Object.assign(this, { lat, lng, getLat: () => lat, getLng: () => lng })
    }
  }
  class LatLngBounds {
    constructor(sw, ne) {
      Object.assign(this, { sw, ne })
    }
    extend() {}
  }
  vi.stubGlobal('kakao', {
    maps: {
      event: { addListener: (_, type, run) => (listeners[type] = run), removeListener() {} },
      Map: class {
        relayout() {}
        setCenter(point) {
          centered(point.lat)
        }
        setBounds(bounds) {
          framed(bounds.sw && [bounds.sw.lat, bounds.sw.lng, bounds.ne.lat, bounds.ne.lng])
        }
        getBounds() {
          return {
            contain: () => false,
            getSouthWest: () => new LatLng(37.5, 127),
            getNorthEast: () => new LatLng(37.6, 127.1),
          }
        }
      },
      LatLng,
      LatLngBounds,
      CustomOverlay: class {
        setMap() {}
        setZIndex() {}
      },
    },
  })
  vi.stubGlobal(
    'ResizeObserver',
    class {
      constructor(run) {
        resize = run
      }
      observe() {}
      disconnect() {}
    },
  )
  const markers = [
    { id: 1, name: '공원', lat: 37.5, lng: 127 },
    { id: 2, name: '카페', lat: 37.6, lng: 127.1 },
  ]
  const wrapper = mount(KakaoMap, { props: { markers, searchable: true } })
  await flushPromises()
  const found = () => wrapper.emitted('search-area') ?? []
  const idle = () => {
    listeners.idle()
    vi.advanceTimersByTime(300)
  }
  // 처음 맞춘 화면이나 목록에서 고른 장소로 옮긴 것은 찾지 않는다.
  expect(framed).toHaveBeenCalledTimes(1)
  idle()
  await wrapper.setProps({ selected: 2 })
  idle()
  vi.runAllTimers()
  expect(found()).toEqual([])

  const canvas = wrapper.get('.map-canvas')
  await canvas.trigger('pointerdown')
  idle()
  await canvas.trigger('wheel')
  idle()
  expect(found()).toEqual([])
  vi.runAllTimers()
  const area = '37.50000,127.00000,37.60000,127.10000'
  expect(found()).toEqual([[area]])
  await wrapper.setProps({ area, markers: [...markers] })
  // 핀을 눌러 아래 칸이 생기면 지도 크기만 바뀐다. 다시 찾거나 옮기지 않는다.
  await canvas.trigger('pointerdown')
  resize()
  idle()
  vi.runAllTimers()
  expect(found()).toHaveLength(1)
  expect(framed).toHaveBeenCalledTimes(1)
  expect(centered).toHaveBeenLastCalledWith(37.6)

  // 뒤로 가서 다른 범위가 되면 그 자리로, 범위를 풀면 결과 전체가 보이게 옮긴다.
  await wrapper.setProps({ area: '35,126,36,127', markers: [...markers] })
  expect(framed).toHaveBeenLastCalledWith([35, 126, 36, 127])
  await wrapper.setProps({ area: '', markers: [...markers] })
  expect(framed).toHaveBeenLastCalledWith(undefined)
  expect(framed).toHaveBeenCalledTimes(3)
  wrapper.unmount()
})

it('종류 핀은 아이콘으로 그리고, 가까이 볼 때만 겹치지 않는 이름을 붙인다', async () => {
  const buttons = []
  let level = 8,
    idle
  const maps = {
    event: {
      addListener: (_, type, handler) => (idle = handler),
      removeListener: vi.fn(),
    },
    Map: class {
      getLevel() {
        return level
      }
      getBounds() {
        return { contain: () => true }
      }
      setBounds() {}
      setCenter() {}
    },
    LatLng: class {},
    LatLngBounds: class {
      extend() {}
    },
    CustomOverlay: class {
      constructor({ content }) {
        buttons.push(content)
      }
      setMap() {}
      setZIndex() {}
    },
  }
  vi.stubGlobal('kakao', { maps })
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      disconnect() {}
    },
  )
  vi.stubGlobal('requestAnimationFrame', () => {})
  // 핀은 지름 30, 이름은 그 아래의 폭 80짜리 상자로 놓는다.
  const at = { 숲길: 0, '옆 카페': 40, '먼 식당': 300 }
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function () {
    const x = at[(this.closest('.pin') ?? this).title]
    const [half, top, bottom] = this.matches('.pin') ? [15, 0, 30] : [40, 34, 56]
    return { left: x - half, right: x + half, top, bottom }
  })
  const markers = [
    { id: 1, name: '숲길', kind: 'attraction', lat: 37.5, lng: 127 },
    { id: 2, name: '옆 카페', kind: 'cafe', lat: 37.5, lng: 127.01 },
    { id: 3, name: '먼 식당', kind: 'restaurant', lat: 37.5, lng: 127.1 },
  ]
  const wrapper = mount(KakaoMap, { props: { markers, icons: true } })
  await flushPromises()
  expect(buttons.map((el) => el.className)).toEqual([
    'pin attraction',
    'pin cafe',
    'pin restaurant',
  ])
  expect(buttons[1].getAttribute('aria-label')).toBe('옆 카페, 카페')
  expect(buttons[1].querySelector('.kind-tile.cafe svg')).not.toBeNull()
  const canvas = wrapper.get('.map-canvas')
  const hidden = () => buttons.map((el) => !!el.querySelector('.pin-name.crowded'))
  idle()
  expect(canvas.classes()).not.toContain('named')
  level = 4
  idle()
  expect(canvas.classes()).toContain('named')
  expect(hidden()).toEqual([false, true, false])
  // 고른 장소의 이름이 먼저 자리를 잡는다.
  await wrapper.setProps({ selected: 2 })
  expect(hidden()).toEqual([true, false, false])
  wrapper.unmount()
})
