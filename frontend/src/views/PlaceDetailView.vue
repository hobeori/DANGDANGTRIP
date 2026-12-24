<script setup>
import RecentReviews from '@/components/reviews/RecentReviews.vue'
import { computed, ref, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { placesApi } from '@/api/places'
import { useTripStore } from '@/stores/trip'
import { useCourseStore } from '@/stores/course'
import { areas, districts, kinds, regionForPlace, today } from '@/utils/trip'
import { longDate } from '@/utils/date'
import { messageOf } from '@/utils/errors'
import { useLoad } from '@/utils/load'
import { directionsTo } from '@/utils/place'
import { useTitle } from '@/utils/title'
import BackLink from '@/components/common/BackLink.vue'
import KakaoMap from '@/components/map/KakaoMap.vue'
import PlaceCard from '@/components/PlaceCard.vue'
import LoadState from '@/components/common/LoadState.vue'
import KindTile from '@/components/common/KindTile.vue'
import PlacePhoto from '@/components/common/PlacePhoto.vue'
const route = useRoute(),
  router = useRouter(),
  course = useCourseStore(),
  trip = useTripStore()
const nearby = ref([]),
  nearError = ref('')
const id = Number(route.params.placeId)
// 일정에서 열면 그 일정의 날짜와 시각으로, 그 밖에는 홈에서 고른 나들이 조건으로 판정한다.
const params = {
  date: route.query.date || trip.form.visit_date || today(),
  time: route.query.time || trip.form.start_time || '10:00',
  area: route.query.area || trip.form.area,
}
const detail = useLoad(async () => {
  const found = await placesApi.detail(id, params)
  loadNearby()
  return found
})
const place = computed(() => detail.result)
useTitle(() => place.value?.name)
async function loadNearby() {
  nearError.value = ''
  try {
    nearby.value = (await placesApi.nearby(id, params)).results
  } catch (e) {
    nearError.value = messageOf(e)
  }
}
const inquiry = ref(''),
  copyResult = ref(''),
  copying = ref(false)
async function copyInquiry() {
  if (copying.value) return
  copying.value = true
  copyResult.value = ''
  try {
    if (!inquiry.value) inquiry.value = (await placesApi.inquiry(id, params)).text
    await navigator.clipboard.writeText(inquiry.value)
    copyResult.value = '문의 문구를 복사했어요.'
  } catch (e) {
    copyResult.value = inquiry.value ? '아래 문구를 직접 선택해 복사해 주세요.' : messageOf(e)
  } finally {
    copying.value = false
  }
}
async function start() {
  Object.assign(trip.form, {
    region: regionForPlace(place.value),
    visit_date: params.date,
    start_time: params.time,
    area: params.area,
    message: '',
  })
  if (await course.recommend(trip.form, place.value)) router.push('/courses/new')
  else if (course.error) openForm.value = true
}
const openForm = ref(false)
onBeforeUnmount(course.cancel)
</script>
<template>
  <BackLink :to="{ path: '/places', query: route.query }">장소 목록</BackLink>
  <section v-if="detail.missing" class="card">
    <h1>장소를 찾을 수 없어요</h1>
    <div class="actions">
      <RouterLink class="primary" to="/places">장소 찾기</RouterLink>
    </div>
  </section>
  <LoadState v-else :state="detail" />
  <div class="columns" v-if="place">
    <div class="stack">
      <PlacePhoto :place="place" size="banner" :fallback="false" tilt />
      <div class="heading">
        <span class="place-label"
          ><KindTile :kind="place.kind" size="icon" /> {{ kinds[place.kind] }} · {{ place.sido }}
          {{ place.sigungu }}</span
        >
        <h1>{{ place.name }}</h1>
        <p class="sub">{{ place.road_address || '도로명주소 미등록' }}</p>
        <a class="outline directions" :href="directionsTo(place)" target="_blank" rel="noopener"
          >카카오맵 길찾기<span class="sr-only"> (새 창)</span></a
        >
      </div>
      <section class="card stack">
        <h2>{{ longDate(params.date) }} {{ params.time }}</h2>
        <p>
          <template v-if="params.area !== 'any'">요청 구역 {{ areas[params.area] }} · </template
          >동반 구역 {{ areas[place.area] || '미확인' }}
        </p>
        <p>
          영업시간 {{ place.open_hours_raw || '미확인' }} · 휴무
          {{ place.closed_days_raw || '미확인' }}
        </p>
        <div v-if="place.check.status === 'check'" class="stack">
          <div class="actions">
            <button class="outline" :disabled="copying" @click="copyInquiry">문의 문구 복사</button>
            <span role="status" class="fine">{{ copyResult }}</span>
          </div>
          <textarea
            v-if="inquiry"
            aria-label="문의 문구"
            readonly
            :value="inquiry"
            rows="4"
            @focus="$event.target.select()"
          ></textarea>
        </div>
      </section>
      <h2>준비물</h2>
      <div class="actions">
        <span v-for="s in place.supplies" :key="s.code" class="tag">{{ s.name }}</span><span
          class="fine"
          v-if="!place.supplies.length"
          >등록된 준비물이 없어요.</span
        >
      </div>
      <h2>1km 안 다른 장소</h2>
      <p class="fine" v-if="!nearby.length">
        {{ nearError || '같은 시간과 구역 조건에 맞는 다른 종류의 장소가 없어요.' }}
      </p>
      <div v-else>
        <PlaceCard
          v-for="p in nearby"
          :key="p.id"
          :place="p"
          :to="{ path: '/places/' + p.id, query: route.query }"
          @select="router.push({ path: '/places/' + p.id, query: route.query })"
        />
      </div>
    </div>
    <aside class="stack">
      <KakaoMap :markers="[place]" :selected="place.id" />
      <template v-if="districts[place.sido] && place.kind === 'attraction'">
        <button class="primary" :disabled="course.busy" @click="start">
          이 여행지에서 댕댕 코스 시작
        </button>
        <p v-if="openForm" class="error">
          {{ course.error }} <RouterLink class="link" to="/">조건 다시 고르기</RouterLink>
        </p>
      </template>
      <p v-else class="note">
        서울·경기·인천의 여행지에서 댕댕 코스를 시작할 수 있어요.
        <RouterLink to="/" class="link">코스 계획하기</RouterLink>
      </p>
      <RecentReviews :place-id="id" />
    </aside>
  </div>
</template>
