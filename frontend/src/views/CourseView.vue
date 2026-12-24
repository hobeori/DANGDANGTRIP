<script setup>
import PlaceInfo from '@/components/common/PlaceInfo.vue'
import BurstDots from '@/components/common/BurstDots.vue'
import CourseShare from '@/components/CourseShare.vue'
import WeatherStrip from '@/components/WeatherStrip.vue'
import { indoorReason, weatherAt } from '@/utils/weather'
import { forecast } from '@/api/weather'
import { ref, computed, onBeforeUnmount, onMounted, inject, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useCourseStore } from '@/stores/course'
import { useTripStore } from '@/stores/trip'
import { useAuthStore } from '@/stores/auth'
import { coursesApi } from '@/api/courses'
import { messageOf } from '@/utils/errors'
import { josa } from '@/utils/josa'
import { longDate } from '@/utils/date'
import { useTitle } from '@/utils/title'
import { postLink } from '@/utils/community'
import { markersOf } from '@/utils/place'
import { areas, distance, kinds, regionLabel, today } from '@/utils/trip'
import TripFilterBar from '@/components/TripFilterBar.vue'
import CourseSlot from '@/components/CourseSlot.vue'
import CourseSupplies from '@/components/CourseSupplies.vue'
import DatePicker from '@/components/DatePicker.vue'
import KakaoMap from '@/components/map/KakaoMap.vue'
const notify = inject('notify')
const route = useRoute(),
  router = useRouter(),
  course = useCourseStore(),
  auth = useAuthStore(),
  trip = useTripStore()
const id = route.params.courseId
const heading = ref(null)
const previewAction = ref(null)
const saveError = ref(null)
const receipt = id && String(course.saveResult?.data.id) === id ? course.saveResult : null
const saved = ref(receipt?.data ?? null),
  error = ref(''),
  selected = ref(),
  hovered = ref(),
  rename = ref(''),
  renaming = ref(false)
const plan = computed(() => (id ? saved.value : course.draft?.result))
useTitle(() => id && saved.value?.title)
const markers = computed(() => markersOf(plan.value?.items))
const date = computed(() => plan.value?.visit_date || course.draft?.params.visit_date)
// 미리 보기 일정과 다른 날을 고르면 그 날짜로 다시 추천받을 수 있게 한다.
const dateChanged = computed(
  () => !id && !!course.draft && trip.form.visit_date !== course.draft.params.visit_date,
)
const editing = ref(false),
  savingError = ref(''),
  badOrder = ref(null)
const target = ref(null),
  options = ref([]),
  area = ref('any'),
  loading = ref(false),
  swapError = ref(''),
  undoError = ref(''),
  undo = ref(null)
const editMessage = ref(''),
  aiError = ref(''),
  asking = ref(false),
  weatherBusy = ref(false),
  weatherError = ref('')
const changedOrder = ref(null)
const pending = ref(null)
const suppliesMessage = ref('')
let waitTimer
function stopWait() {
  clearTimeout(waitTimer)
  pending.value = null
}
function startWait(item, message) {
  stopWait()
  waitTimer = setTimeout(() => {
    pending.value = { order: item?.order, message }
  }, 400)
}
function closeOptions() {
  request++
  stopWait()
  target.value = null
  loading.value = false
}
// 대기 표시만 위한 단서다. 실제 교체 순서는 서버 응답을 따른다.
function requestedItem(message) {
  const clause = message.split(/그대로 두고|유지하고/).at(-1)
  if (/바꾸지|말고|그대로|유지|건드리지|또는|거나/.test(clause)) return
  const mentions = {
    attraction: /여행지|공원|산책지/,
    restaurant: /식당|음식점|점심/,
    cafe: /카페|커피숍/,
  }
  const kindsMentioned = Object.keys(mentions).filter((kind) => mentions[kind].test(clause))
  if (kindsMentioned.length !== 1) return
  const [kind] = kindsMentioned
  const [, action] = clause.split(mentions[kind])
  if (/^(?:만|를|을|로|으로)\s*(?:실내|야외|바꿔|바꾸|변경|교체)/.test(action)) {
    return saved.value.items.find((item) => item.place.kind === kind)
  }
}
function searchMessage(item, indoor) {
  if (!item) return '요청에 맞는 대안을 찾고 있어요.'
  const condition = indoor ? '실내 동반이 확인된' : '조건에 맞는 다른'
  return `${condition} ${josa(kinds[item.place.kind], '을')} 찾고 있어요.`
}
function countSupplyChanges(before, after) {
  const codes = (supplies) => new Set(supplies.common.map((s) => s.code))
  const prev = codes(before)
  const next = codes(after)
  const changed = new Set([...prev, ...next].filter((code) => prev.has(code) !== next.has(code)))
  const carriers = (supplies) =>
    supplies.carrier_required_at.map((c) => `${c.order}:${c.place}`).sort()
  if (JSON.stringify(carriers(before)) !== JSON.stringify(carriers(after))) changed.add('carrier')
  return changed.size
}
function applyReplacement(data, item, isUndo = false) {
  const count = countSupplyChanges(saved.value.supplies, data.supplies)
  suppliesMessage.value = count ? `준비물이 ${count}개 바뀌었어요.` : ''
  undo.value = isUndo ? null : item
  saved.value = data
  selected.value = data.items.find((i) => i.order === item.order).place.id
  target.value = null
  weatherError.value = ''
  aiError.value = ''
  highlight(item.order)
}
const searchRadius = ref(1)
const wider = computed(() => [1, 2, 3, 5].find((r) => r > searchRadius.value))
const alternativeMessage = computed(() => {
  if (!target.value || loading.value || swapError.value || options.value.length) return ''
  const radius = `반경 ${searchRadius.value}km 안`
  const item = saved.value.items.find((i) => i.order === target.value)
  const condition = area.value === 'any' ? '조건에 맞는 다른' : areas[area.value] + ' 동반이 확인된'
  const kind = josa(kinds[item.place.kind], '이')
  const suggestion = wider.value ? '반경을 넓혀 보세요.' : '구역 조건을 바꿔 보세요.'
  return `${radius}에 ${condition} ${kind} 없어요. 기존 일정은 그대로예요. ${suggestion}`
})
const editField = ref(null)
const cafeAdvice = computed(() => {
  const cafe = saved.value?.items.find(
    (i) => i.order === 3 && (i.place.area === 'outdoor' || i.place.area == null),
  )
  if (!cafe || !saved.value.weather?.available) return null
  const hour = weatherAt(saved.value.weather, cafe.time)
  if (!hour || !indoorReason(hour)) return null
  const reason = hour.pty || hour.pop >= 60 ? '강수확률 ' + hour.pop + '%' : indoorReason(hour)
  return { item: cafe, reason: hour.period ? hour.period + ' ' + reason : reason }
})
function suggestEdit() {
  if (!editMessage.value.trim())
    editMessage.value =
      saved.value.items.length === 3
        ? '공원과 식당은 그대로 두고 카페만 실내로 바꿔 줘.'
        : '카페만 실내로 바꿔 줘.'
  editField.value?.focus()
}
async function findIndoor() {
  const item = cafeAdvice.value.item
  selected.value = item.place.id
  alternatives(item, 'indoor')
  await nextTick()
  document.getElementById('options-' + item.order)?.focus()
}
let changeTimer
function highlight(order) {
  clearTimeout(changeTimer)
  changedOrder.value = order
  changeTimer = setTimeout(() => (changedOrder.value = null), 1800)
}
async function refreshWeather(switchDemo = false) {
  if (weatherBusy.value || editing.value) return
  const current = saved.value
  weatherBusy.value = true
  weatherError.value = ''
  try {
    const result = switchDemo
      ? await coursesApi.changeDemo(id, !current.weather.demo_rain)
      : await forecast(current.base_place.id, current.visit_date)
    if (!result.available && result.reason === 'UPSTREAM' && current.weather?.available) {
      weatherError.value = '갱신에 실패해 이전 예보를 표시하고 있어요.'
    } else {
      current.weather = result
      closeOptions()
      aiError.value = ''
    }
  } catch {
    weatherError.value = current.weather?.available
      ? '갱신에 실패해 이전 예보를 표시하고 있어요.'
      : '예보를 불러오지 못했어요. 다시 시도해 주세요.'
  } finally {
    weatherBusy.value = false
  }
}
const askDisabled = computed(
  () =>
    editing.value ||
    weatherBusy.value ||
    !editMessage.value.trim() ||
    saved.value?.remaining_today === 0,
)
async function ask() {
  if (askDisabled.value) return
  closeOptions()
  const version = request
  const item = requestedItem(editMessage.value)
  startWait(item, searchMessage(item, editMessage.value.includes('실내')))
  suppliesMessage.value = ''
  asking.value = true
  editing.value = true
  aiError.value = ''
  let order
  try {
    const data = await coursesApi.aiEdit(id, editMessage.value, saved.value.version)
    if (version !== request) return
    undoError.value = ''
    order = data.order
    applyReplacement(
      data,
      saved.value.items.find((i) => i.order === order),
    )
    editMessage.value = ''
  } catch (e) {
    aiError.value = messageOf(e)
    if (e.response?.status === 429 && e.response?.data?.code !== 'AI_DAILY_LIMIT')
      aiError.value += ' ‘다른 곳 보기’에서 직접 선택할 수 있어요.'
  } finally {
    stopWait()
    asking.value = false
    editing.value = false
  }
  await nextTick()
  if (version !== request) return
  if (order) document.getElementById('undo-' + order)?.focus()
  else editField.value?.focus()
}
let request = 0
onMounted(async () => {
  if (!id && course.newPreview) previewAction.value?.focus()
  if (receipt) {
    rename.value = saved.value.title
    heading.value.focus()
    if (receipt.created) notify('내 코스에 저장했어요')
    return
  }
  if (id) loadSaved()
})
async function loadSaved() {
  error.value = ''
  try {
    saved.value = await coursesApi.detail(id)
    rename.value = saved.value.title
  } catch (e) {
    error.value = messageOf(e)
  }
}
onBeforeUnmount(() => {
  request++
  stopWait()
  clearTimeout(changeTimer)
  course.newPreview = null
  course.cancel()
})
function select(placeId) {
  selected.value = placeId
  document.getElementById('slot-' + placeId)?.scrollIntoView?.({ block: 'nearest' })
}
async function generate() {
  const draft = course.draft
  const base =
    draft?.params.base_place_id && draft.params.region === trip.form.region
      ? draft.result.base_place
      : undefined
  if (await course.recommend(trip.form, base, { showSlots: true })) {
    savingError.value = ''
    badOrder.value = null
    selected.value = undefined
    if (!draft) {
      await nextTick()
      previewAction.value?.focus()
    }
  }
}
const saveLabel = computed(() => (auth.isLoggedIn ? '내 코스에 저장' : '로그인하고 저장하기'))
async function save() {
  if (!auth.isLoggedIn) return router.push({ path: '/login', query: { next: '/courses/new' } })
  if (course.saving || course.busy || !course.draft) return
  savingError.value = ''
  badOrder.value = null
  try {
    const res = await course.save()
    // 저장 응답은 상세와 같은 형식이다. 이번 화면 이동에서만 사용한다.
    course.saveResult = { data: res.data, created: res.status === 201 }
    await router.replace('/courses/' + res.data.id)
  } catch (e) {
    savingError.value = messageOf(e)
    badOrder.value = e.response?.data?.detail?.order
    // 위의 버튼으로 저장해도 아래에 뜬 이유를 놓치지 않게 한다.
    await nextTick()
    saveError.value?.focus()
  } finally {
    course.saveResult = null
  }
}
async function change(remove = false) {
  if (editing.value || weatherBusy.value) return
  if (remove && !confirm('저장한 코스를 삭제할까요? 작성한 후기는 그대로 남아요.')) return
  editing.value = true
  error.value = ''
  try {
    if (remove) {
      await coursesApi.remove(id)
      await router.replace('/my/courses')
    } else {
      const renamed = await coursesApi.rename(id, rename.value)
      Object.assign(saved.value, renamed)
      renaming.value = false
    }
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    editing.value = false
  }
}
async function alternatives(item, filter = item.area, radius = saved.value.radius_km) {
  if (editing.value || weatherBusy.value) return
  aiError.value = ''
  searchRadius.value = radius
  const version = ++request
  target.value = item.order
  area.value = filter
  loading.value = true
  startWait(item, searchMessage(item, filter === 'indoor'))
  swapError.value = ''
  options.value = []
  try {
    const data = await coursesApi.alternatives(id, item.order, filter, radius)
    if (version === request) options.value = data
  } catch (e) {
    if (version === request) swapError.value = messageOf(e)
  } finally {
    if (version === request) {
      stopWait()
      loading.value = false
    }
  }
}
async function swap(item, next, isUndo = false) {
  if (editing.value || weatherBusy.value) return
  const version = ++request
  editing.value = true
  loading.value = false
  swapError.value = ''
  undoError.value = ''
  suppliesMessage.value = ''
  startWait(
    item,
    isUndo ? '이전 장소를 다시 확인하고 있어요.' : '선택한 장소의 방문 조건을 확인하고 있어요.',
  )
  let focusId = isUndo ? 'show-options-' : 'undo-'
  try {
    const data = await coursesApi.replace(
      id,
      item.order,
      {
        place_id: next.place.id,
        area: next.area,
        ...(!isUndo && searchRadius.value > saved.value.radius_km
          ? { radius_km: searchRadius.value }
          : {}),
      },
      saved.value.version,
    )
    if (version !== request) return
    applyReplacement(data, item, isUndo)
  } catch (e) {
    if (isUndo) undoError.value = messageOf(e)
    else swapError.value = messageOf(e)
    focusId = isUndo ? 'undo-error-' : 'swap-error-'
  } finally {
    stopWait()
    editing.value = false
  }
  await nextTick()
  if (version === request) document.getElementById(focusId + item.order)?.focus()
}
</script>
<template>
  <p class="sr-only" role="status">{{ alternativeMessage }}</p>
  <div class="actions between heading">
    <h1 ref="heading" tabindex="-1">{{ id ? plan?.title || '저장한 코스' : '댕댕 코스' }}</h1>
    <div class="actions" v-if="saved">
      <RouterLink v-if="saved.visit_date < today()" class="outline" :to="postLink(saved)">{{
        saved.post_id ? '공개한 코스 보기' : '커뮤니티에 공개하기'
      }}</RouterLink>
      <RouterLink to="/my/courses" class="link">내 코스 목록</RouterLink>
      <button class="outline" :disabled="editing" @click="renaming = !renaming">이름 수정</button>
      <button class="link" @click="change(true)" :disabled="editing">삭제</button>
    </div>
    <button
      v-else-if="!id && plan"
      form="save-course"
      class="primary"
      :disabled="course.saving || course.busy"
    >
      {{ saveLabel }}
    </button>
  </div>
  <form v-if="renaming" class="actions" @submit.prevent="change()">
    <label>코스 이름<input required maxlength="50" v-model.trim="rename" /></label
    ><button class="primary" :disabled="editing">수정 저장</button>
  </form>
  <p v-if="error" class="error" role="alert">
    {{ error }}
    <button v-if="!saved" type="button" class="link" @click="loadSaved">다시 불러오기</button>
  </p>
  <section v-if="!id" class="when">
    <DatePicker v-model="trip.form.visit_date" :summary="!plan" />
    <div v-if="dateChanged" class="actions when-change">
      <p class="fine">고른 날짜가 아래 미리 보기 일정과 달라요.</p>
      <button
        type="button"
        class="outline"
        :aria-disabled="course.busy || course.saving"
        @click="!course.busy && !course.saving && generate()"
      >
        이 날짜로 다시 추천받기
      </button>
    </div>
  </section>
  <div v-if="!id && !plan" class="columns">
    <div class="stack">
      <h2>수도권 나들이 계획하기</h2>
      <TripFilterBar :date-field="false" @generate="generate" />
    </div>
    <KakaoMap home />
  </div>
  <div
    class="columns"
    v-if="plan"
    :class="{ 'recommendation-reveal': !id && course.newPreview?.reveal }"
  >
    <div class="stack plan">
      <details v-if="!id" class="plan-bar morph">
        <summary ref="previewAction">
          <strong>{{ longDate(date) }}</strong>
          <span class="plan-area"
            >{{ regionLabel(plan.region) }} · 반경 {{ plan.radius_km }}km</span
          >
          <span class="plan-edit"
            >조건 수정
            <svg class="chevron" width="14" height="14" viewBox="0 0 24 24" aria-hidden="true">
              <path d="m5 9 7 7 7-7" />
            </svg>
          </span>
        </summary>
        <TripFilterBar :date-field="false" @generate="generate" />
      </details>
      <div v-else class="plan-bar">
        <strong>{{ longDate(date) }}</strong>
        <span class="plan-area">{{ regionLabel(plan.region) }} · 반경 {{ plan.radius_km }}km</span>
        <span class="tag">
          <template v-if="receipt?.created">
            <svg class="save-check" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
              <path
                d="M2 8.4 6 12.2 14 3.8"
                pathLength="1"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
            <BurstDots confetti />
          </template>
          저장 완료
        </span>
      </div>
      <WeatherStrip
        :times="plan.items.map((i) => i.time)"
        :labels="plan.items.map((i) => kinds[i.place.kind])"
        :place="plan.base_place.name"
        :weather="plan.weather"
        :busy="weatherBusy"
        :animate-changes="!!id"
      >
        <template v-if="id" #actions="{ alert }">
          <section
            class="forecast-actions"
            :class="{ 'weather-advice': cafeAdvice }"
            aria-label="예보와 일정 변경"
          >
            <div role="status">
              <p v-if="cafeAdvice" class="forecast-summary">
                <strong>{{ cafeAdvice.item.time }} · {{ cafeAdvice.item.place.name }}</strong>
                {{ cafeAdvice.reason }} 예보예요.
                {{
                  cafeAdvice.item.place.area === 'outdoor'
                    ? '이 카페의 동반 구역은 야외예요.'
                    : '이 카페의 실내 동반 여부는 확인되지 않았어요.'
                }}
              </p>
              <p v-else-if="alert" class="forecast-summary">{{ alert }}</p>
              <p v-else class="fine">예보가 바뀌어도 직접 교체하기 전까지 일정은 유지돼요.</p>
              <p v-if="weatherError" class="warn">{{ weatherError }}</p>
            </div>
            <div class="actions">
              <template v-if="cafeAdvice">
                <button
                  class="outline find-indoor"
                  :disabled="editing || weatherBusy"
                  @click="findIndoor"
                >
                  실내 카페 찾기
                </button>
                <button
                  v-if="plan.ai_configured !== false && plan.remaining_today !== 0"
                  class="link suggest-edit"
                  :disabled="editing || weatherBusy"
                  @click="suggestEdit"
                >
                  {{ editMessage.trim() ? 'AI 요청 확인하기' : 'AI 요청문 채우기' }}
                </button>
              </template>
              <button
                v-if="typeof plan.weather?.demo_rain === 'boolean'"
                class="outline demo-switch"
                :aria-disabled="editing || weatherBusy"
                @click="refreshWeather(true)"
              >
                {{ plan.weather.demo_rain ? '시연 · 맑음으로 전환' : '시연 · 오후 비로 전환' }}
              </button>
              <button
                v-else
                class="link"
                :aria-disabled="editing || weatherBusy"
                @click="refreshWeather()"
              >
                예보 새로고침
              </button>
            </div>
          </section>
        </template>
        <template v-if="id" #note>직접 교체하기 전까지 일정은 유지돼요.</template>
      </WeatherStrip>
      <p v-for="n in plan.notices" :key="n.code" class="warn">{{ n.text }}</p>
      <h2 class="sr-only">방문 일정</h2>
      <ol class="route" :class="{ fresh: !id && course.newPreview }">
        <CourseSlot
          v-for="i in plan.items"
          :key="i.order"
          :item="i"
          :changed="changedOrder === i.order"
          :previous-name="i.order === undo?.order ? undo.place.name : undefined"
          :pending="pending?.order === i.order"
          :fixed="pending?.order != null && pending.order !== i.order"
          :day="date"
          :editable="!!id"
          :busy="editing || weatherBusy"
          :selected="selected === i.place.id"
          @select="select(i.place.id)"
          @hover="hovered = $event"
          @alternatives="alternatives(i)"
        >
          <p v-if="i.order === badOrder" class="error">{{ savingError }}</p>
          <p role="status" :class="i.order === undo?.order ? 'change-reason' : 'sr-only'">
            {{ i.order === undo?.order ? plan.explanation : '' }}
          </p>
          <template #undo>
            <div v-if="i.order === undo?.order" class="change-summary">
              <button
                :id="'undo-' + i.order"
                class="outline"
                :disabled="editing || weatherBusy"
                @click="swap(i, undo, true)"
              >
                되돌리기
              </button>
              <p
                v-if="i.order === undo?.order && undoError"
                class="error"
                role="alert"
                :id="'undo-error-' + i.order"
                tabindex="-1"
              >
                {{ undoError }}
              </p>
            </div>
          </template>
          <template #alternatives>
            <p role="status" :class="pending?.order === i.order ? 'edit-wait' : 'sr-only'">
              {{ pending?.order === i.order ? pending.message : '' }}
            </p>
            <section
              class="card stack alternatives"
              :id="'options-' + i.order"
              tabindex="-1"
              :aria-busy="loading"
              :aria-label="i.place.name + ' 대안'"
              v-if="i.order === target"
            >
              <div class="actions between">
                <label class="inline"
                  >동반 구역<select
                    v-model="area"
                    :disabled="editing || weatherBusy"
                    @change="alternatives(i, area, searchRadius)"
                  >
                    <option v-for="key in ['any', 'indoor', 'outdoor']" :key="key" :value="key">
                      {{ areas[key] }}
                    </option>
                  </select></label
                ><button class="link" :disabled="editing" @click="closeOptions">닫기</button>
              </div>
              <p
                class="error"
                v-if="swapError"
                role="alert"
                :id="'swap-error-' + i.order"
                tabindex="-1"
              >
                {{ swapError }}
              </p>
              <p v-else-if="alternativeMessage" class="note" aria-hidden="true">
                {{ alternativeMessage }}
              </p>
              <p v-else-if="searchRadius > plan.radius_km" class="fine">
                선택하면 코스 반경도 {{ searchRadius }}km로 넓어져요. 되돌리기는 장소만 복원해요.
              </p>
              <div class="alternative" v-for="o in options" :key="o.place.id">
                <strong>{{ o.place.name }}</strong>
                <PlaceInfo :place="o.place" :check="o.check" />
                <div class="actions between">
                  <span class="fine">기준지에서 {{ distance(o.distance_m) }}</span>
                  <button
                    class="outline"
                    :aria-label="josa(o.place.name, '로') + ' 교체'"
                    :disabled="editing || weatherBusy"
                    @click="swap(i, o)"
                  >
                    이곳으로 교체
                  </button>
                </div>
              </div>
              <button
                v-if="wider && !loading"
                class="link expand-search"
                :disabled="editing || weatherBusy"
                @click="alternatives(i, area, wider)"
              >
                반경 {{ wider }}km까지 더 찾기
              </button>
            </section>
          </template>
        </CourseSlot>
      </ol>
      <p role="status" :class="pending && !pending.order ? 'edit-wait' : 'sr-only'">
        {{ pending && !pending.order ? pending.message : '' }}
      </p>
      <p class="note" v-if="id && plan.ai_configured === false">
        AI가 연결되지 않았어요. 바꾸려는 장소의 ‘다른 곳 보기’에서 직접 선택할 수 있어요.
      </p>
      <form v-else-if="id" class="card stack ai-edit" @submit.prevent="ask">
        <label
          >AI로 한 곳 바꾸기
          <input
            :readonly="asking"
            aria-describedby="ai-edit-error"
            ref="editField"
            name="editMessage"
            v-model="editMessage"
            required
            maxlength="200"
            placeholder="공원과 식당은 그대로 두고 카페만 실내로 바꿔 줘"
          />
        </label>
        <div class="actions between">
          <span class="fine">{{
            plan.remaining_today === 0
              ? '오늘은 다른 곳 보기에서 직접 골라 주세요.'
              : plan.remaining_today != null
                ? '오늘 남은 횟수 ' + plan.remaining_today + '회'
                : '한 번에 한 장소만 바꿀 수 있어요.'
          }}</span>
          <button class="primary" :aria-disabled="askDisabled">한 곳 바꾸기</button>
        </div>
        <p id="ai-edit-error" role="alert" :class="aiError ? 'error' : 'sr-only'">{{ aiError }}</p>
      </form>
    </div>
    <aside class="stack">
      <KakaoMap
        :markers="markers"
        :selected="selected"
        :hovered="hovered"
        :fresh="!id && !!course.newPreview"
        course
        @select="select"
      />
      <section class="card stack">
        <h2>함께 챙길 준비물</h2>
        <p role="status" class="supplies-change" :class="suppliesMessage ? 'fine' : 'sr-only'">
          {{ suppliesMessage }}
        </p>
        <CourseSupplies :items="plan.items" :supplies="plan.supplies" />
      </section>
      <CourseShare v-if="saved" :id="id" v-model="saved.share_token" :disabled="editing" />
      <form id="save-course" class="save stack" v-if="!id && course.draft" @submit.prevent="save">
        <label
          >코스 이름<input name="title" required maxlength="50" v-model="course.draft.title"
        /></label>
        <button
          class="primary"
          :disabled="course.saving || course.busy || !course.draft.title.trim()"
        >
          {{ saveLabel }}
        </button>
        <p class="error" v-if="savingError" ref="saveError" role="alert" tabindex="-1">
          {{ badOrder ? badOrder + '번째 장소를 확인해 주세요.' : savingError }}
        </p>
      </form>
    </aside>
  </div>
</template>

<style scoped>
.heading h1:focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 4px;
  border-radius: 4px;
}
.save-check {
  color: var(--accent);
}
@media (prefers-reduced-motion: no-preference) {
  .save-check path {
    stroke-dasharray: 1;
    animation: draw-check var(--dur-3) var(--ease-out);
  }
}
@keyframes draw-check {
  from {
    stroke-dashoffset: 1;
  }
  to {
    stroke-dashoffset: 0;
  }
}
</style>
