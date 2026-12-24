<script setup>
// 바로 담는 코스의 상세: 일정과 지도를 보고 날짜를 골라 내 코스에 담는다.
import { computed, inject, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { coursePostsApi } from '@/api/community'
import { coursesApi } from '@/api/courses'
import { reviewsApi } from '@/api/reviews'
import { useAuthStore } from '@/stores/auth'
import { useCourseStore } from '@/stores/course'
import { courseArea } from '@/utils/community'
import { isDate, longDate } from '@/utils/date'
import { reasonOf } from '@/utils/errors'
import { useSubmit, vArrived } from '@/utils/form'
import { useLoad } from '@/utils/load'
import { markersOf } from '@/utils/place'
import { useTitle } from '@/utils/title'
import { distance, initialTripDate, today } from '@/utils/trip'
import CourseStops from '@/components/CourseStops.vue'
import DatePicker from '@/components/DatePicker.vue'
import BackLink from '@/components/common/BackLink.vue'
import DogPills from '@/components/common/DogPills.vue'
import LoadState from '@/components/common/LoadState.vue'
import KakaoMap from '@/components/map/KakaoMap.vue'
import ReviewCard from '@/components/reviews/ReviewCard.vue'
const route = useRoute(),
  router = useRouter(),
  auth = useAuthStore(),
  builder = useCourseStore()
const notify = inject('notify', () => {})
const id = route.params.postId
const post = useLoad(() => coursePostsApi.detail(id)),
  reviews = useLoad(() => reviewsApi.list({ course: id }))
const course = computed(() => post.result)
useTitle(() => course.value?.title)
const selected = ref(),
  hovered = ref()

// 로그인하고 돌아오면 고른 날짜를 이어 쓴다.
const asked = route.query.date
const date = ref(isDate(asked) && asked >= today() ? asked : initialTripDate())
const copying = ref(false),
  copyError = ref('')
watch(date, () => (copyError.value = ''))
async function copy() {
  if (copying.value) return
  if (!auth.isLoggedIn) {
    const next = `${route.path}?date=${date.value}`
    return router.push({ path: '/login', query: { next } })
  }
  copying.value = true
  copyError.value = ''
  try {
    const { course_id, created } = await coursePostsApi.copy(id, date.value)
    // 저장한 직후처럼 상세 화면이 체크와 알림을 보여 준다. 이번 화면 이동에서만 쓴다.
    builder.saveResult = { data: await coursesApi.detail(course_id), created }
    if (!created) notify('이 날짜로 이미 담아 둔 코스예요')
    await router.push('/courses/' + course_id)
  } catch (e) {
    const order = e.response?.data?.detail?.order
    const blocked = course.value.items.find((item) => item.order === order)
    copyError.value = (blocked ? blocked.place.name + ' · ' : '') + reasonOf(e)
  } finally {
    builder.saveResult = null
    copying.value = false
  }
}

const removal = useSubmit(async () => {
  await coursePostsApi.remove(id)
  notify('코스 공개를 취소했어요')
  return '/community/courses'
})
function unpublish() {
  if (confirm('커뮤니티에서 이 코스를 내릴까요? 내 코스와 후기는 그대로 남아요.')) removal.submit()
}
</script>
<template>
  <BackLink to="/community/courses">바로 담는 코스</BackLink>
  <LoadState :state="post" />
  <template v-if="course">
    <div class="actions between heading page-head">
      <div>
        <h1 v-arrived>{{ course.title }}</h1>
        <p v-if="course.intro" class="post-intro">{{ course.intro }}</p>
        <p class="sub">
          {{ course.author.nickname }} · {{ longDate(course.visit_date) }} 방문 ·
          {{ courseArea(course) }} · 직선 {{ distance(course.distance_m) }}
        </p>
        <DogPills :dogs="course.dogs" />
      </div>
      <div v-if="course.is_owner" class="actions">
        <RouterLink class="outline" :to="'/courses/' + course.course_id">내 코스 보기</RouterLink>
        <button type="button" class="link" :disabled="removal.busy" @click="unpublish">
          공개 취소
        </button>
      </div>
    </div>
    <p v-if="removal.error" class="error" role="alert">{{ removal.error }}</p>
    <div class="columns post-layout">
      <CourseStops
        v-model:selected="selected"
        v-model:hovered="hovered"
        :items="course.items"
        :date="date"
      />
      <aside class="stack">
        <form class="card stack copy-form" @submit.prevent="copy">
          <DatePicker v-model="date" :days="5" />
          <button class="primary" :disabled="copying || !date">
            {{ auth.isLoggedIn ? '내 일정으로 담기' : '로그인하고 담기' }}
          </button>
          <p v-if="copyError" class="error" role="alert">{{ copyError }}</p>
          <p class="fine">
            같은 순서와 시각으로 담아요. 고른 날의 영업과 동반 조건은 다시 확인해요.
          </p>
        </form>
        <KakaoMap
          :markers="markersOf(course.items)"
          :selected="selected"
          :hovered="hovered"
          course
          @select="selected = $event"
        />
      </aside>
      <section class="stack">
        <h2>이 코스의 후기 {{ reviews.result?.count }}</h2>
        <LoadState :state="reviews">아직 이 코스에 남긴 후기가 없어요.</LoadState>
        <ReviewCard
          v-for="review in reviews.result?.results"
          :key="review.id"
          :review="{ ...review, course_post_id: null }"
        />
      </section>
    </div>
  </template>
</template>
