<script setup>
// 바로 담는 코스와 보호자들의 추천 코스를 모두 보는 화면
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { coursePostsApi, recommendedApi } from '@/api/community'
import { useAuthStore } from '@/stores/auth'
import { countOf, useConditions, useLoad } from '@/utils/load'
import { SIZE_LABEL } from '@/utils/size'
import BoardHead from '@/components/community/BoardHead.vue'
import CourseCard from '@/components/community/CourseCard.vue'
import RecommendedCard from '@/components/community/RecommendedCard.vue'
import FilterChips from '@/components/common/FilterChips.vue'
import ListPager from '@/components/common/ListPager.vue'
import LoadState from '@/components/common/LoadState.vue'
const picks = useRoute().name === 'recommended-courses'
const auth = useAuthStore(),
  router = useRouter()
const ALL = '수도권'
const sizes = { '': '모든 크기', ...SIZE_LABEL }
const regions = { [ALL]: '수도권 전체', 서울: '서울', 경기: '경기', 인천: '인천' }
const { condition, page, reset } = useConditions()
const region = condition('region', ALL),
  size = condition('size'),
  favorites = condition('favorites')
const onlyFavorites = computed({
  get: () => favorites.value === 'true',
  set(on) {
    if (!on || auth.isLoggedIn) favorites.value = on ? 'true' : ''
    else router.push({ path: '/login', query: { next: '/community/recommended?favorites=true' } })
  },
})
const filtered = computed(() => region.value !== ALL || !!size.value || onlyFavorites.value)
const list = useLoad(picks ? recommendedApi.list : coursePostsApi.list, () => ({
  region: region.value,
  size: size.value || undefined,
  favorites: favorites.value || undefined,
  page: page.value,
}))
</script>
<template>
  <BoardHead />
  <div class="actions between board-filters">
    <FilterChips v-if="picks" v-model="size" legend="강아지 크기" :options="sizes" />
    <FilterChips
      v-model="region"
      legend="지역"
      :options="regions"
      :counts="list.result?.region_counts ?? {}"
    />
    <label v-if="picks" class="inline multi-toggle"
      ><input v-model="onlyFavorites" type="checkbox" />즐겨찾기만</label
    >
    <FilterChips v-else v-model="size" legend="강아지 크기" :options="sizes" />
  </div>
  <div class="actions between board-count">
    <strong aria-live="polite">코스 {{ countOf(list) }}</strong>
    <RouterLink v-if="picks" class="link go" to="/community/recommended/new"
      >추천 코스 올리기</RouterLink
    >
    <RouterLink v-else class="link go" to="/community/courses/new">내 코스 공개하기</RouterLink>
  </div>
  <LoadState :state="list">
    <template v-if="filtered">
      고른 조건에 맞는 코스가 없어요.
      <button type="button" class="link" @click="reset">조건 지우기</button>
    </template>
    <template v-else-if="picks">
      아직 추천 코스가 없어요. 함께 가기 좋았던 곳을 엮어 올려 주세요.
    </template>
    <template v-else>아직 공개된 코스가 없어요. 다녀온 코스를 처음으로 나눠 보세요.</template>
  </LoadState>
  <h2 class="sr-only">코스 목록</h2>
  <div class="card-grid" :class="{ refreshing: list.slow }" :aria-busy="list.busy">
    <component
      :is="picks ? RecommendedCard : CourseCard"
      v-for="course in list.result?.results"
      :key="course.id"
      :course="course"
    />
  </div>
  <ListPager v-model="page" :state="list" />
</template>
