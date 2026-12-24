<script>
// 상세로 떠날 때 목록 칸을 보던 자리. 뒤로 와서 같은 방문 기록이 다시 열리면 그 자리로 되돌린다.
let left = {}
</script>
<script setup>
import { computed, reactive, ref, watch, nextTick } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { placesApi } from '@/api/places'
import { kinds, districts } from '@/utils/trip'
import { messageOf } from '@/utils/errors'
import { motionAllowed } from '@/utils/motion'
import FilterChips from '@/components/common/FilterChips.vue'
import PlaceCard from '@/components/PlaceCard.vue'
import KakaoMap from '@/components/map/KakaoMap.vue'
const route = useRoute(),
  router = useRouter()
const defaults = { q: '', sido: '', sigungu: '', kind: '', bounds: '' }
const form = reactive({ ...defaults })
const selected = computed(() => Number(route.query.selected) || undefined)
const hovered = ref()
const page = computed(() => Number(route.query.page) || 1)
const retry = ref(0)
const result = ref(null),
  error = ref(''),
  busy = ref(false),
  waiting = ref(false)
// 결과 수가 이전 검색과 달라졌을 때만 숫자를 한 번 튀긴다.
const recounted = ref(false)
// 지도를 움직여 고른 장소가 이번 쪽에서 빠져도, 지도에 보이는 동안은 핀과 이름을 남긴다.
const kept = ref(null)
const listed = computed(() => result.value?.results.find((p) => p.id === selected.value))
const selectedPlace = computed(
  () => listed.value ?? (kept.value?.id === selected.value ? kept.value : undefined),
)
const markers = computed(() => {
  const results = result.value?.results ?? []
  return selectedPlace.value && !listed.value ? [...results, selectedPlace.value] : results
})
// 목록을 담은 칸과 결과 수 줄, 지금 보여 주는 쪽
const panel = ref(null),
  summary = ref(null)
let shown = 1
// 검색에 쓰는 값만 주소에서 읽는다. 새로고침하거나 상세에서 돌아와도 그대로 이어진다.
const conditions = computed(() =>
  Object.fromEntries(
    [...Object.keys(defaults), 'page']
      .filter((key) => route.query[key])
      .map((key) => [key, route.query[key]]),
  ),
)
watch(
  [() => JSON.stringify(conditions.value), retry],
  async (_, __, cleanup) => {
    let ignore = false
    waiting.value = false
    const timer = setTimeout(() => (waiting.value = true), 400)
    cleanup(() => {
      clearTimeout(timer)
      ignore = true
    })
    for (const key in defaults) form[key] = conditions.value[key] ?? defaults[key]
    busy.value = true
    error.value = ''
    try {
      const data = await placesApi.list({ ...form, page: page.value })
      if (ignore) return
      const first = !result.value,
        turned = !first && shown !== page.value
      shown = page.value
      recounted.value = !!result.value && data.count !== result.value.count
      result.value = data
      await nextTick()
      const returned = first && left.entry === history.state?.position
      panel.value.scrollTop = returned ? left.top : 0
      if (returned) return
      if (selected.value) reveal(selected.value, first)
      // 휴대폰은 화면 전체가 움직이므로 쪽을 넘기면 목록 처음으로 돌아간다.
      else if (turned) summary.value.scrollIntoView?.({ block: 'nearest' })
    } catch (e) {
      if (!ignore) error.value = messageOf(e)
    } finally {
      clearTimeout(timer)
      if (!ignore) {
        busy.value = false
        waiting.value = false
      }
    }
  },
  { immediate: true },
)
// 고른 줄이 보이게 목록 칸만 움직인다. 지도가 위에 있는 휴대폰에서는 지도를 보던 자리를 지킨다.
// 상세에서 돌아왔을 때만 화면까지 옮겨 보던 줄을 찾아 준다.
function reveal(id, whole) {
  const row = document.getElementById('place-' + id)
  if (!row) return
  if (whole) return row.scrollIntoView?.({ block: 'nearest' })
  const at = row.getBoundingClientRect(),
    frame = panel.value.getBoundingClientRect()
  // 결과 수 줄은 목록 위에 붙어 있으므로 그 아래부터 보이는 자리다.
  const top = frame.top + summary.value.offsetHeight
  if (at.top < top) panel.value.scrollTop += at.top - top
  else if (at.bottom > frame.bottom) panel.value.scrollTop += at.bottom - frame.bottom
}
onBeforeRouteLeave(() => {
  left = { entry: history.state?.position, top: panel.value.scrollTop }
})
function select(id) {
  router.replace({ query: { ...route.query, selected: id } })
  reveal(id)
}
function submit() {
  router.push({ query: Object.fromEntries(Object.entries(form).filter(([, v]) => v !== '')) })
}
// 필터는 고르는 대로 바로 적용한다. 적어 둔 장소 이름도 함께 검색한다.
const filtersOpen = ref(false),
  filterButton = ref(null)
const picked = computed(() => ['sido', 'sigungu'].filter((key) => conditions.value[key]).length)
// 종류는 지도 위의 버튼으로 고른다.
const kind = computed({
  get: () => form.kind,
  set(value) {
    form.kind = value
    submit()
  },
})
function closeFilters() {
  filtersOpen.value = false
  filterButton.value.focus()
}
function pickRegion() {
  form.sigungu = form.bounds = ''
  submit()
}
// ‘중구’처럼 여러 지역에 있는 이름을 구분하려고 시·군·구는 지역과 함께 고른다.
const districtGroups = computed(() =>
  form.sido ? { [form.sido]: districts[form.sido] } : districts,
)
const district = computed({
  get: () => (form.sigungu ? `${form.sido} ${form.sigungu}` : ''),
  set(value) {
    if (value) [form.sido, form.sigungu] = value.split(' ')
    else form.sigungu = ''
    form.bounds = ''
    submit()
  },
})
// 지도를 움직이면 지역 필터 대신 보이는 범위에서 찾는다. 이름과 종류는 그대로 함께 찾는다.
// 움직일 때마다 뒤로 가기가 쌓이지 않게 주소를 바꿔 쓰고, 고른 장소는 범위 안에 있으면 그대로 둔다.
function followMap(bounds) {
  Object.assign(form, { sido: '', sigungu: '', bounds })
  const query = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ''))
  const [south, west, north, east] = bounds.split(',').map(Number)
  const place = selectedPlace.value
  if (place && place.lat > south && place.lat < north && place.lng > west && place.lng < east) {
    kept.value = place
    query.selected = place.id
  }
  router.replace({ query })
}
function clearArea() {
  form.bounds = ''
  submit()
}
// 지운 장소 이름은 낱말별로 흩어지게 잠깐 남긴다. 입력값은 바로 비운다.
const dissolving = ref([])
watch(
  () => form.q,
  (typed) => typed && (dissolving.value = []),
)
const scatter = (i) => ({
  '--i': Math.min(i, 6),
  '--dx': ((i % 3) - 1) * 14 + 'px',
  '--dy': -10 - (i % 4) * 5 + 'px',
  '--dr': ((i % 5) - 2) * 7 + 'deg',
})
function reset() {
  if (form.q && motionAllowed()) dissolving.value = form.q.split(/\s+/)
  Object.assign(form, defaults)
  router.push('/places')
}
</script>
<template>
  <div class="search-layout">
    <section class="search-panel">
      <div class="search-head">
        <h1>장소 찾기</h1>
        <p class="fine">서울·경기·인천에서 반려견과 함께할 수 있는 곳이에요.</p>
        <form class="search-bar" role="search" @submit.prevent="submit">
          <div class="search-field">
            <input
              type="search"
              v-model.trim="form.q"
              placeholder="이름, 동네, 종류로 검색"
              aria-label="이름, 동네, 종류로 검색"
              enterkeyhint="search"
            />
            <button class="send" aria-label="검색">
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                <circle cx="11" cy="11" r="6.5" />
                <path d="m16 16 4.5 4.5" />
              </svg>
            </button>
            <div v-if="dissolving.length" class="dissolve" aria-hidden="true">
              <span
                v-for="(word, i) in dissolving"
                :key="i"
                :style="scatter(i)"
                @animationend="i === dissolving.length - 1 && (dissolving = [])"
                >{{ word }}</span
              >
            </div>
          </div>
          <button
            ref="filterButton"
            type="button"
            class="outline filter-toggle"
            aria-controls="place-filters"
            :aria-expanded="filtersOpen"
            @click="filtersOpen = !filtersOpen"
          >
            <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
              <path d="M4 8h8m6 0h2M4 16h2m6 0h8" />
              <circle cx="15" cy="8" r="2.6" />
              <circle cx="9" cy="16" r="2.6" />
            </svg>
            필터
            <span v-if="picked" class="filter-count"
              >{{ picked }}<span class="sr-only">개 적용</span></span
            >
          </button>
        </form>
        <Transition name="unroll">
          <div
            v-if="filtersOpen"
            id="place-filters"
            class="filters"
            role="group"
            aria-label="검색 필터"
            @keydown.esc="closeFilters"
          >
            <button class="link" type="button" @click="reset">초기화</button>
            <fieldset>
              <legend>지역</legend>
              <div class="choices">
                <label v-for="name in ['', ...Object.keys(districts)]" :key="name"
                  ><input
                    type="radio"
                    name="sido"
                    :value="name"
                    v-model="form.sido"
                    @change="pickRegion"
                  />{{ name || '수도권 전체' }}</label
                >
              </div>
            </fieldset>
            <label
              >시·군·구<select v-model="district" name="sigungu">
                <option value="">전체</option>
                <optgroup v-for="(names, sido) in districtGroups" :key="sido" :label="sido">
                  <option v-for="name in names" :key="name" :value="`${sido} ${name}`">
                    {{ name }}
                  </option>
                </optgroup>
              </select></label
            >
          </div>
        </Transition>
      </div>
      <!-- 화면에서는 지도 위에 놓이지만, 키보드로는 목록보다 먼저 고른다. -->
      <div class="map-tools">
        <FilterChips v-model="kind" legend="장소 종류" :options="{ '': '전체', ...kinds }" />
      </div>
      <div ref="panel" class="search-body">
        <h2 class="sr-only">검색 결과</h2>
        <div ref="summary" class="search-count">
          <p class="fine" aria-live="polite">
            <template v-if="waiting">검색 중</template>
            <template v-else-if="result"
              >{{ conditions.bounds ? '지도 범위 안' : '검색 결과' }}
              <strong :key="result.count" :class="{ 'count-pop': recounted }">{{
                result.count.toLocaleString('ko-KR')
              }}</strong>곳</template
            >
          </p>
          <button v-if="conditions.bounds" class="link" type="button" @click="clearArea">
            지도 범위 해제
          </button>
        </div>
        <p class="error" v-if="error" role="alert">
          {{ error }} <button class="link" @click="retry++">다시 검색</button>
          <span v-if="result?.count">이전 결과를 표시하고 있어요.</span>
        </p>
        <div v-if="waiting && !result" class="results" aria-hidden="true">
          <div class="skeleton place" v-for="n in 3" :key="n">
            <span class="skeleton-pin"></span>
            <div>
              <span class="skeleton-title"></span>
              <span class="skeleton-text"></span>
            </div>
          </div>
        </div>
        <div v-if="!busy && !error && result?.count === 0" class="note">
          조건에 맞는 장소가 없어요.
          <template v-if="conditions.bounds">지도를 옮기거나 넓혀 보세요.</template>
          <button v-else class="link" @click="reset">
            {{ picked || conditions.kind ? '필터 모두 해제하기' : '검색어 지우기' }}
          </button>
        </div>
        <div class="results" :class="{ refreshing: waiting && result }" :aria-busy="busy">
          <PlaceCard
            v-for="p in result?.results"
            :key="p.id"
            :place="p"
            :selected="selected === p.id"
            @select="select"
            @hover="hovered = $event"
            :to="{ path: '/places/' + p.id, query: { ...route.query, selected: p.id } }"
          />
        </div>
        <div v-if="result?.count" class="actions pagination">
          <button
            class="outline"
            :disabled="!result.previous"
            @click="router.push({ query: { ...conditions, page: page - 1 } })"
          >
            이전
          </button>
          <span>{{ page }} / {{ Math.ceil(result.count / 20) }}</span>
          <button
            class="outline"
            :disabled="!result.next"
            @click="router.push({ query: { ...conditions, page: page + 1 } })"
          >
            다음
          </button>
        </div>
      </div>
    </section>
    <KakaoMap
      :markers="markers"
      :selected="selected"
      :hovered="hovered"
      icons
      searchable
      :area="conditions.bounds"
      @select="select"
      @search-area="followMap"
    >
      <template v-if="selectedPlace" #selection>
        <div class="map-selection" aria-live="polite">
          <strong>{{ selectedPlace.name }}</strong>
          <RouterLink
            class="link"
            :to="{ path: '/places/' + selectedPlace.id, query: route.query }"
            :aria-label="selectedPlace.name + ' 상세 보기'"
            >상세 보기</RouterLink
          >
        </div>
      </template>
    </KakaoMap>
  </div>
</template>
