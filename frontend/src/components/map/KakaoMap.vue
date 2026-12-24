<script>
let loading
function loadSdk() {
  if (window.kakao?.maps?.Map) return Promise.resolve(window.kakao.maps)
  if (loading) return loading
  const key = import.meta.env.VITE_KAKAO_JS_KEY
  if (!key) return Promise.reject(new Error('지도 키 없음'))
  loading = new Promise((resolve, reject) => {
    const script = document.createElement('script')
    function failed() {
      clearTimeout(timer)
      script.onload = script.onerror = null
      script.remove()
      reject(new Error('지도 연결 실패'))
    }
    const timer = setTimeout(failed, 6000)
    script.src =
      'https://dapi.kakao.com/v2/maps/sdk.js?appkey=' + encodeURIComponent(key) + '&autoload=false'
    script.onload = () => {
      try {
        if (!window.kakao?.maps?.load) return failed()
        window.kakao.maps.load(() => {
          if (!window.kakao?.maps?.Map) return failed()
          clearTimeout(timer)
          resolve(window.kakao.maps)
        })
      } catch {
        failed()
      }
    }
    script.onerror = failed
    document.head.appendChild(script)
  }).catch((e) => {
    loading = null
    throw e
  })
  return loading
}
</script>
<script setup>
import { distance, kinds } from '@/utils/trip'
import { STEP, duration, motionAllowed } from '@/utils/motion'
import { computed, h, onMounted, onBeforeUnmount, ref, render, watch } from 'vue'
import KindTile from '@/components/common/KindTile.vue'
const props = defineProps({
  markers: { type: Array, default: () => [] },
  selected: Number,
  // 목록에서 커서나 포커스가 있는 장소
  hovered: Number,
  course: Boolean,
  home: Boolean,
  // 방금 받은 추천은 번호와 연결선을 순서대로 그린다.
  fresh: Boolean,
  // 번호 대신 종류 아이콘을 쓰고, 가까이 보면 이름도 붙인다.
  icons: Boolean,
  // 사람이 지도를 움직이고 멈추면 보이는 범위를 알린다.
  searchable: Boolean,
  // 지금 검색한 지도 범위. '남,서,북,동' 순서의 위도와 경도
  area: { type: String, default: '' },
})
const emit = defineEmits(['select', 'search-area'])
const slots = defineSlots()
const box = ref(null),
  failed = ref(false),
  connecting = ref(false)
const configured = !!import.meta.env.VITE_KAKAO_JS_KEY
const loadingMap = computed(() => !failed.value && connecting.value && configured)
const valid = computed(() =>
  props.markers.filter((p) => Number.isFinite(p.lat) && Number.isFinite(p.lng)),
)
const legs = computed(() =>
  props.course
    ? valid.value.slice(1).flatMap((p, i) => {
        const from = valid.value[i]
        return p.leg_m == null ? [] : [{ id: p.id, from: from.order, to: p.order, meters: p.leg_m }]
      })
    : [],
)
// 지도는 추천이 처음 도착해 화면에 놓일 때만 원형으로 연다.
const opening = props.fresh
let map, maps, ro
let drawn = false
// 화면이 옮긴 것과 사람이 옮긴 것을 구분한다. framed는 지도가 이미 보여 주고 있는 범위다.
let touched = false,
  framed = '',
  timer
const touch = () => (touched = true)
// 이어서 움직이는 동안에는 기다렸다가 마지막 자리만 한 번 찾는다.
function settle() {
  if (!touched) return
  touched = false
  clearTimeout(timer)
  timer = setTimeout(searchArea, 400)
}
function hold() {
  touched = false
  clearTimeout(timer)
}
function searchArea() {
  const bounds = map.getBounds()
  const corners = [bounds.getSouthWest(), bounds.getNorthEast()]
  framed = corners.flatMap((p) => [p.getLat().toFixed(5), p.getLng().toFixed(5)]).join(',')
  if (framed !== props.area) emit('search-area', framed)
}
// 주소에 남은 범위로 열거나 뒤로 가면 그 자리를 다시 보여 준다.
function frameArea() {
  if (framed === props.area) return
  framed = props.area
  const [south, west, north, east] = framed.split(',').map(Number)
  if (![south, west, north, east].every(Number.isFinite)) return
  hold()
  map.setBounds(
    new maps.LatLngBounds(new maps.LatLng(south, west), new maps.LatLng(north, east)),
    0,
    0,
    0,
    0,
  )
}
const pins = new Map()
const segments = new Map()
// 최대 세 곳의 좌표와 연결선은 유지하고, 가까운 번호만 양옆으로 펼친다.
function layoutCoursePins() {
  if (!props.course || !map || !pins.size) return
  const projection = map.getProjection()
  const points = [...pins.values()]
    .map(({ button, point }) => {
      delete button.dataset.side
      const { x, y } = projection.containerPointFromCoords(point)
      return { button, x, y }
    })
    .sort((a, b) => a.x - b.x)
  const near = (a, b, gap) => a !== b && Math.abs(a.x - b.x) < gap && Math.abs(a.y - b.y) < 40
  let group = points.filter((a) => points.some((b) => near(a, b, 40)))
  if (group.length < 2) return
  if (points.some((a) => !group.includes(a) && group.some((b) => near(a, b, 64)))) group = points
  const offset = group.length === 2 ? '24px' : '42px'
  for (const [pin, side] of [
    [group[0], 'left'],
    [group.at(-1), 'right'],
  ]) {
    pin.button.dataset.side = side
    pin.button.style.setProperty('--pin-offset', offset)
  }
}
// 가까이 봤을 때만 이름을 붙이고, 다른 핀이나 이름과 겹치는 것은 숨긴다. 고른 장소를 먼저 놓는다.
const NAME_LEVEL = 5
function layoutNames() {
  if (!props.icons || !map || !box.value) return
  const named = map.getLevel() <= NAME_LEVEL
  box.value.classList.toggle('named', named)
  if (!named) return
  const rows = [...pins.values()].map(({ button }) => ({
    button,
    name: button.querySelector('.pin-name'),
    rect: button.getBoundingClientRect(),
  }))
  rows.sort((a, b) => b.button.matches('.selected') - a.button.matches('.selected'))
  const taken = rows.map(({ button, rect }) => ({ button, rect }))
  for (const { button, name } of rows) {
    const rect = name.getBoundingClientRect()
    // 고른 장소의 이름은 늘 보이므로 다른 이름이 비켜 간다.
    const crowded =
      !button.matches('.selected') &&
      taken.some(
        (other) =>
          other.button !== button &&
          rect.left < other.rect.right &&
          rect.right > other.rect.left &&
          rect.top < other.rect.bottom &&
          rect.bottom > other.rect.top,
      )
    name.classList.toggle('crowded', crowded)
    if (!crowded) taken.push({ button, rect })
  }
}
function pinIcon(place) {
  const icon = document.createElement('span')
  icon.className = 'pin-icon'
  render(h(KindTile, { kind: place.kind, size: 'icon' }), icon)
  const name = document.createElement('span')
  name.className = 'pin-name'
  name.textContent = place.name
  return [icon, name]
}
function clear() {
  for (const { overlay } of pins.values()) overlay.setMap(null)
  for (const line of segments.values()) line.setMap(null)
  pins.clear()
  segments.clear()
}
// 앞 장소에서 다음 장소로 선을 늘린다. 끝나면 실제 좌표를 그대로 쓴다.
function extend(line, from, to, order) {
  if (!line.setPath || !motionAllowed()) return
  const total = duration('--dur-3') || 400
  const start = performance.now() + order * STEP + STEP / 2
  line.setPath([from.point, from.point])
  requestAnimationFrame(function step(now) {
    if (!line.getMap()) return
    const left = 1 - Math.min(1, Math.max(0, (now - start) / total))
    const at = (axis) => to[axis] + (from[axis] - to[axis]) * left ** 3
    line.setPath([from.point, left ? new maps.LatLng(at('lat'), at('lng')) : to.point])
    if (left) requestAnimationFrame(step)
  })
}
function syncSegments(points) {
  const paths = new Map()
  for (let i = 1; i < points.length; i++) {
    const a = valid.value[i - 1],
      b = valid.value[i]
    const key = [a.id, a.lat, a.lng, b.id, b.lat, b.lng].join('/')
    paths.set(key, {
      from: { lat: a.lat, lng: a.lng, point: points[i - 1] },
      to: { lat: b.lat, lng: b.lng, point: points[i] },
      order: props.fresh ? i - 1 : 0,
    })
  }
  for (const [key, line] of segments) {
    if (paths.has(key)) continue
    line.setMap(null)
    segments.delete(key)
  }
  for (const [key, { from, to, order }] of paths) {
    if (segments.has(key)) continue
    const line = new maps.Polyline({
      map,
      path: [from.point, to.point],
      strokeColor: getComputedStyle(box.value).getPropertyValue('--accent').trim(),
      strokeStyle: 'shortdash',
      strokeWeight: 4,
    })
    segments.set(key, line)
    if (props.fresh || drawn) extend(line, from, to, order)
  }
}
function draw(resize = false) {
  if (!map) return
  if (!props.course) clear()
  let fit = resize || !pins.size
  for (const [id, pin] of pins) {
    const p = valid.value.find((m) => m.id === id)
    if (
      p &&
      p.lat === pin.lat &&
      p.lng === pin.lng &&
      p.order === pin.order &&
      p.name === pin.button.title
    )
      continue
    pin.overlay.setMap(null)
    pins.delete(id)
  }
  const bounds = new maps.LatLngBounds()
  const points = valid.value.map((p, index) => {
    const existing = pins.get(p.id)
    const point = existing?.point ?? new maps.LatLng(p.lat, p.lng)
    bounds.extend(point)
    if (existing) return point
    if (!fit && !map.getBounds().contain(point)) fit = true
    const button = document.createElement('button')
    button.className = 'pin number' + (p.id === props.selected ? ' selected' : '')
    if (props.course && (props.fresh || drawn)) {
      button.classList.add('pop')
      button.style.setProperty('--i', props.fresh ? index : 0)
    }
    if (p.id === props.hovered) button.classList.add('lift')
    if (props.icons) {
      button.classList.replace('number', p.kind)
      button.append(...pinIcon(p))
    } else button.textContent = p.order ?? index + 1
    button.title = p.name
    button.setAttribute('aria-pressed', String(p.id === props.selected))
    button.setAttribute('aria-label', props.icons ? `${p.name}, ${kinds[p.kind]}` : p.name)
    button.onclick = () => emit('select', p.id)
    const overlay = new maps.CustomOverlay({
      content: button,
      map,
      position: point,
      zIndex: p.id === props.selected ? 5 : 2,
    })
    pins.set(p.id, { button, point, overlay, lat: p.lat, lng: p.lng, order: p.order })
    return point
  })
  if (props.course) syncSegments(points)
  drawn = points.length > 0
  if (props.area) {
    frameArea()
    fit = false
  } else framed = ''
  if (fit) hold()
  const pad = props.course ? 64 : 48
  // 지도 위에 도구를 놓은 화면은 핀이 그 아래에 가리지 않게 위쪽을 더 비운다.
  if (fit && points.length > 1) map.setBounds(bounds, slots.tools ? 88 : 48, pad, 48, pad)
  else if (fit && points.length) map.setCenter(points[0])
  layoutCoursePins()
  if (props.icons) requestAnimationFrame(layoutNames)
}
async function connect() {
  if (connecting.value) return
  connecting.value = true
  try {
    maps = await loadSdk()
    if (!box.value) return
    map = new maps.Map(box.value, { center: new maps.LatLng(37.5665, 126.978), level: 5 })
    draw()
    if (props.course) maps.event.addListener(map, 'idle', layoutCoursePins)
    if (props.searchable) maps.event.addListener(map, 'idle', settle)
    if (props.icons) maps.event.addListener(map, 'idle', layoutNames)
    ro = new ResizeObserver(() => {
      touched = false
      map.relayout()
      draw(true)
      // 이름 칸이 생겨 지도가 줄어도 고른 핀은 보이게 둔다.
      const point = props.area && pins.get(props.selected)?.point
      if (point && !map.getBounds().contain(point)) map.setCenter(point)
    })
    ro.observe(box.value)
    failed.value = false
  } catch {
    ro?.disconnect()
    map = null
    clear()
    failed.value = true
  } finally {
    connecting.value = false
  }
}
onMounted(connect)
watch(valid, () => draw())
watch(
  () => props.selected,
  (id) => {
    for (const [key, { button, point, overlay }] of pins) {
      const active = key === id
      if (active === button.classList.contains('selected')) continue
      button.classList.toggle('selected', active)
      button.setAttribute('aria-pressed', String(active))
      overlay.setZIndex(active ? 5 : 2)
      if (active && !map.getBounds().contain(point)) {
        touched = false
        map.setCenter(point)
      }
    }
    layoutNames()
  },
)
watch(
  () => props.hovered,
  (id) => {
    for (const [key, { button, overlay }] of pins) {
      const lifted = key === id
      button.classList.toggle('lift', lifted)
      overlay.setZIndex(lifted ? 6 : key === props.selected ? 5 : 2)
    }
  },
)
onBeforeUnmount(() => {
  clearTimeout(timer)
  ro?.disconnect()
  if (map && props.course) maps.event.removeListener(map, 'idle', layoutCoursePins)
  if (map && props.searchable) maps.event.removeListener(map, 'idle', settle)
  if (map && props.icons) maps.event.removeListener(map, 'idle', layoutNames)
  clear()
})
</script>
<template>
  <div class="map" :class="{ scenic: home, opening }">
    <div class="map-surface">
      <div
        ref="box"
        :aria-hidden="failed"
        class="map-canvas"
        aria-label="카카오 지도"
        @pointerdown.capture="touch"
        @wheel.capture.passive="touch"
      ></div>
      <p :class="loadingMap ? 'map-label' : 'sr-only'" role="status">
        {{ loadingMap ? '지도를 연결하고 있어요.' : '' }}
      </p>
      <div v-if="slots.tools" class="map-tools"><slot name="tools" /></div>
      <div :class="failed ? 'map-fallback' : 'sr-only'">
        <div class="actions" :class="home && failed ? 'map-label' : 'between'">
          <p class="fine" role="status">
            <template v-if="failed">
              {{ configured ? '지도를 불러오지 못했어요.' : '지도 연결 전' }} ·
              {{ home ? '추천 목록을 이용해 주세요' : '목록에서 장소를 선택하세요.' }}
            </template>
          </p>
          <button
            v-if="failed && configured"
            type="button"
            class="link retry-sdk"
            :disabled="connecting"
            @click="connect"
          >
            {{ connecting ? '연결 중…' : '지도 다시 연결' }}
          </button>
        </div>
        <div v-if="failed && !home" class="map-index">
          <button
            v-for="(p, i) in valid"
            :key="p.id"
            :aria-pressed="selected === p.id"
            @click="emit('select', p.id)"
          >
            <KindTile v-if="icons" :kind="p.kind" size="icon" />
            <span v-else class="pin number">{{ p.order ?? i + 1 }}</span><span
              >{{ p.name
              }}<small class="fine" v-if="p.leg_m != null">
                · 직선 {{ distance(p.leg_m) }}</small
              ></span
            >
          </button>
        </div>
      </div>
    </div>
    <div v-if="legs.length && !failed" class="map-legs" role="group" aria-label="구간별 직선거리">
      <span v-for="leg in legs" :key="leg.id" class="map-distance">
        <strong>{{ leg.from }} → {{ leg.to }}</strong> 직선 {{ distance(leg.meters) }}
      </span>
    </div>
    <slot name="selection" />
  </div>
</template>
