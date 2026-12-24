<script setup>
import RegionWeather from '@/components/RegionWeather.vue'
import WeatherStrip from '@/components/WeatherStrip.vue'
import RecentReviews from '@/components/reviews/RecentReviews.vue'
import { computed, nextTick, ref, watch, onBeforeUnmount } from 'vue'
import { placesApi } from '@/api/places'
import { useCourseStore } from '@/stores/course'
import { useTripStore } from '@/stores/trip'
import { useAuthStore } from '@/stores/auth'
import { useDogsStore } from '@/stores/dogs'
import PlacePhoto from '@/components/common/PlacePhoto.vue'
import TripFilterBar from '@/components/TripFilterBar.vue'
import CourseSlot from '@/components/CourseSlot.vue'
import KakaoMap from '@/components/map/KakaoMap.vue'
import { messageOf } from '@/utils/errors'
import { josa } from '@/utils/josa'
import { longDate } from '@/utils/date'
import { motionAllowed, playOnce, vRest, vUnfold } from '@/utils/motion'
import { category, locationOf, markersOf } from '@/utils/place'
import { kinds, regionLabel } from '@/utils/trip'
const trip = useTripStore(),
  course = useCourseStore(),
  auth = useAuthStore(),
  dogs = useDogsStore()
// 제목의 '댕댕이'는 등록한 강아지 이름으로 바꾼다. 네 마리부터는 한 줄에 들어가게 줄여 쓴다.
watch(
  () => auth.isLoggedIn,
  (loggedIn) => loggedIn && dogs.load().catch(() => {}),
  { immediate: true },
)
const companions = computed(() => {
  const names = auth.isLoggedIn ? dogs.list.map((dog) => dog.name).filter(Boolean) : []
  if (!names.length) return '댕댕이'
  if (names.length > 3) return `${names.slice(0, 3).join(', ')} 외 ${names.length - 3}마리`
  return names.join(', ')
})
// 제목은 한 문장을 두 줄로 나눠 쓴다. 둘째 줄이 묻는 말이다.
const headline = computed(() => [
  ['오늘', josa(companions.value, '와'), '함께'],
  ['어디로', '떠나볼까요?'],
])
// 제목은 새로고침한 뒤 한 번만 떠오른다. 이름이 늦게 와도 그 낱말만 제자리에서 바뀐다.
const rising = ref(playOnce('home-title'))
// 첫 화면 사진은 같은 자리에 두 겹으로 놓는다. 앞 겹에는 걷는 사람과 반려견만 남겨 글자가 그 뒤로 지나간다.
const scene = { 'home-meadow': [1600, 2400, 3200], 'home-walkers': [1600, 2400, 4200] }
const images = import.meta.env.BASE_URL + 'images/'
const sceneFiles = (name, widths) =>
  widths.map((w) => `${images}${name}-${w}.webp ${w}w`).join(', ')
const places = ref([]),
  error = ref(''),
  loading = ref(false),
  retry = ref(0)
watch(
  () => [
    trip.form.visit_date,
    trip.form.start_time,
    trip.form.region,
    trip.form.area,
    trip.form.tags.join(),
    retry.value,
  ],
  async (_, __, cleanup) => {
    let ignore = false
    cleanup(() => (ignore = true))
    const f = trip.form
    if (!f.visit_date || !f.start_time) {
      loading.value = false
      return
    }
    loading.value = true
    error.value = ''
    try {
      const params = new URLSearchParams({
        date: f.visit_date,
        time: f.start_time,
        area: f.area,
        region: f.region,
      })
      f.tags.forEach((tag) => params.append('tag', tag))
      const data = await placesApi.top(params)
      if (!ignore) places.value = data.results
    } catch (e) {
      if (!ignore) error.value = messageOf(e)
    } finally {
      if (!ignore) loading.value = false
    }
  },
  { immediate: true },
)
// 처음 홈에는 지도를 두지 않는다. 추천을 받은 뒤에만 아래에 일정과 지도를 펼친다.
const shown = ref(false),
  selected = ref(),
  hovered = ref(),
  resultHeading = ref(null),
  heroForm = ref(null)
const slotKinds = [kinds.attraction, kinds.restaurant, kinds.cafe]
const plan = computed(() => (shown.value ? course.draft?.result : null))
const planDate = computed(() => course.draft?.params.visit_date)
// 기다리는 동안에는 보낸 조건을, 도착하면 서버가 알아들은 지역까지 반영한 조건을 쓴다.
const asked = computed(() =>
  plan.value ? { ...plan.value, visit_date: planDate.value } : trip.form,
)
const resultVisible = computed(() => !!plan.value || course.waitingTimes.length > 0)
const resultMarkers = computed(() => markersOf(plan.value?.items))
function select(placeId) {
  selected.value = placeId
  document.getElementById('slot-' + placeId)?.scrollIntoView?.({ block: 'nearest' })
}
const bringUp = (element, block) =>
  element?.scrollIntoView?.({ block, behavior: motionAllowed() ? 'smooth' : 'auto' })
// 기다리는 칸이 뜨면 그 자리로 내려가 일정이 놓이는 장면을 처음부터 보여 준다.
watch(
  () => course.waitingTimes.length > 0,
  (waiting) => waiting && bringUp(resultHeading.value, 'start'),
  { flush: 'post' },
)
async function generate(place) {
  if (course.busy || course.saving) return
  const made = await course.recommend(trip.form, place, { showSlots: true })
  if (made) {
    selected.value = hovered.value = undefined
    shown.value = true
  }
  await nextTick()
  if (made) {
    resultHeading.value?.focus({ preventScroll: true })
    bringUp(resultHeading.value, 'start')
  } else if (course.error) bringUp(heroForm.value?.querySelector('[role=alert]'), 'center')
}
onBeforeUnmount(() => {
  course.cancel()
  // 나중에 댕댕 코스 화면을 열 때 홈에서 보여 준 전환을 반복하지 않는다.
  course.newPreview = null
})
</script>
<template>
  <section class="home-hero">
    <div class="hero-scene" aria-hidden="true">
      <picture v-for="(widths, layer) in scene" :key="layer" :class="layer">
        <source
          media="(max-width: 680px)"
          :srcset="sceneFiles(`${layer}-narrow`, [900, 1400, 2000])"
          sizes="max(115vw, 500px)"
        />
        <img
          :src="`${images}${layer}-1600.webp`"
          :srcset="sceneFiles(layer, widths)"
          sizes="min(134vw, 2590px)"
          width="3200"
          height="1281"
          alt=""
          fetchpriority="high"
        />
      </picture>
      <!-- 한 바퀴가 이어지도록 같은 글자를 두 번 놓는다. -->
      <div v-rest class="hero-letters">
        <span v-for="n in 2" :key="n">DANG DANG TRIP</span>
      </div>
    </div>
    <h1 class="home-title" :style="{ '--chars': headline[0].join(' ').length }">
      <span v-for="(line, l) in headline" :key="l" class="title-line"
        ><template v-if="rising"
          ><!-- 이름이 여럿이면 이름 사이에서도 줄을 나눌 수 있게 띄어쓰기마다 상자를 둔다. --><template
            v-for="(word, i) in line"
            :key="i"
            ><span class="word" @animationend="l && i && (rising = false)"
              ><template v-for="(piece, j) in word.split(' ')" :key="j"
                >{{ j ? ' ' : ''
                }}<span class="piece"
                  ><span :style="{ '--i': l * 3 + i }">{{ piece }}</span></span
                ></template
              ></span
            >{{ ' ' }}</template
          ></template
        ><template v-else>{{ line.join(' ') + ' ' }}</template></span
      >
    </h1>
    <p class="sub">수도권에서 방문 시간과 동반 구역에 맞는 일정을 찾아보세요.</p>
    <div ref="heroForm" class="hero-form">
      <TripFilterBar :preview="false" @generate="generate()" />
    </div>
  </section>
  <section v-if="resultVisible" class="home-result section" aria-labelledby="home-result-title">
    <div class="actions between home-result-head">
      <div>
        <h2 id="home-result-title" ref="resultHeading" tabindex="-1">추천 일정</h2>
        <p class="fine">
          {{ longDate(asked.visit_date) }} · {{ regionLabel(asked.region) }} · 반경
          {{ asked.radius_km }}km
        </p>
      </div>
      <RouterLink v-if="plan" class="primary" to="/courses/new">자세히 보고 저장하기</RouterLink>
    </div>
    <div class="columns">
      <div
        class="stack home-result-list"
        :class="{
          refreshing: plan && course.busy,
          'recommendation-reveal': plan && course.newPreview?.reveal,
        }"
        :aria-busy="course.busy"
      >
        <template v-if="!plan">
          <ol
            class="recommendation-slots stacked"
            aria-label="예정 시각과 장소 종류"
            aria-busy="true"
          >
            <li v-for="(time, index) in course.waitingTimes" :key="time">
              <time>{{ time }}</time> {{ slotKinds[index] }}
              <span class="place-name"><span></span></span>
            </li>
          </ol>
          <p class="plan-wait">조건을 확인하고 있어요.</p>
        </template>
        <!-- 일정은 기다리던 칸과 같은 자리에 놓는다. 안내와 예보는 아래에 이어 아무것도 밀지 않는다. -->
        <template v-else>
          <ol class="route" :class="{ fresh: course.newPreview }">
            <CourseSlot
              v-for="i in plan.items"
              :key="i.order"
              :item="i"
              :day="planDate"
              :selected="selected === i.place.id"
              @select="select(i.place.id)"
              @hover="hovered = $event"
            />
          </ol>
          <p v-for="n in plan.notices" :key="n.code" class="warn">{{ n.text }}</p>
          <WeatherStrip
            plain
            :times="plan.items.map((i) => i.time)"
            :labels="plan.items.map((i) => kinds[i.place.kind])"
            :place="plan.base_place.name"
            :weather="plan.weather"
          />
        </template>
      </div>
      <aside class="stack">
        <KakaoMap
          :markers="resultMarkers"
          :selected="selected"
          :hovered="hovered"
          :fresh="!!course.newPreview"
          course
          @select="select"
        />
      </aside>
    </div>
  </section>
  <!-- 여행지가 정해지면 위의 일정에서 그곳의 날씨를 보여 준다. -->
  <RegionWeather v-else />
  <RouterLink v-if="course.draft && !resultVisible" class="link draft-link" to="/courses/new"
    >이전 초안 보기</RouterLink
  >
  <section class="section picks">
    <div>
      <h2>이번 주 추천 여행지</h2>
      <p class="sub">고르면 그곳에서 출발하는 하루 일정을 추천해요.</p>
      <RouterLink class="link" to="/places">장소 더 보기</RouterLink>
    </div>
    <div>
      <p role="alert" class="error" v-if="error">
        {{ error }}
        <button type="button" class="link" @click="retry++">다시 불러오기</button>
      </p>
      <p class="note" v-else-if="!loading && !places.length">
        조건에 맞는 여행지가 없어요. 지역을 넓히거나 방문 시각을 조정해 보세요.
      </p>
      <ol :aria-busy="loading">
        <li v-for="(p, i) in places" :key="p.id" v-unfold class="pick">
          <span class="pick-order" aria-hidden="true">{{ i + 1 }}</span>
          <div>
            <h3>
              <button
                type="button"
                :aria-disabled="loading || course.busy"
                @click="!loading && generate(p)"
              >
                {{ p.name }}
              </button>
            </h3>
            <p class="pick-meta">
              {{ locationOf(p) }} <span class="tag">{{ category(p) }}</span>
            </p>
          </div>
          <PlacePhoto
            :place="p"
            size="sm"
            :fallback="false"
            tilt
            @click="!loading && generate(p)"
          />
        </li>
      </ol>
    </div>
  </section>
  <RecentReviews class="section" />
</template>
