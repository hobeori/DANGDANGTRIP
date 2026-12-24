<script setup>
// 장소 후기를 모두 보는 화면
import { computed, ref, watch } from 'vue'
import { reviewsApi } from '@/api/reviews'
import { countOf, useConditions, useLoad } from '@/utils/load'
import { SIZE_LABEL } from '@/utils/size'
import BoardHead from '@/components/community/BoardHead.vue'
import FilterChips from '@/components/common/FilterChips.vue'
import ListPager from '@/components/common/ListPager.vue'
import LoadState from '@/components/common/LoadState.vue'
import ReviewCard from '@/components/reviews/ReviewCard.vue'
const { condition, page, reset } = useConditions()
const size = condition('size'),
  multi = condition('multi'),
  q = condition('q'),
  place = condition('place'),
  ordering = condition('ordering', '-created_at')
const several = computed({
  get: () => multi.value === 'true',
  set: (on) => (multi.value = on ? 'true' : ''),
})
const filtered = computed(() => !!(size.value || multi.value || q.value || place.value))
const list = useLoad(reviewsApi.list, () => ({
  size: size.value || undefined,
  multi: multi.value || undefined,
  q: q.value || undefined,
  place: place.value || undefined,
  ordering: ordering.value,
  page: page.value,
}))
// 장소 상세의 ‘후기 더 보기’로 오면 그 장소의 후기만 보여 준다.
const placeName = computed(() => list.result?.results[0]?.place.name ?? '고른 장소')
// 적는 동안에는 기다렸다가 잠시 멈추면 찾는다.
const name = ref(q.value)
watch(name, (text, _, cleanup) => {
  const timer = setTimeout(() => (q.value = text.trim()), 240)
  cleanup(() => clearTimeout(timer))
})
function clear() {
  name.value = ''
  reset()
}
</script>
<template>
  <BoardHead />
  <div class="actions board-filters">
    <FilterChips v-model="size" legend="강아지 크기" :options="{ '': '전체', ...SIZE_LABEL }" />
    <label class="inline multi-toggle"><input v-model="several" type="checkbox" />2마리 이상</label>
    <input
      v-model="name"
      class="board-search"
      type="search"
      maxlength="100"
      aria-label="장소 이름으로 검색"
      placeholder="장소 이름으로 검색"
      autocomplete="off"
    />
    <button
      v-if="place"
      type="button"
      class="place-filter"
      :aria-label="placeName + ' 후기만 보기 해제'"
      @click="place = ''"
    >
      {{ placeName }}
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
    </button>
  </div>
  <div class="actions between board-count">
    <strong aria-live="polite">후기 {{ countOf(list) }}</strong>
    <select v-model="ordering" class="sort" aria-label="정렬">
      <option value="-created_at">최신순</option>
      <option value="-like_count">좋아요순</option>
    </select>
  </div>
  <LoadState :state="list">
    <template v-if="filtered">
      고른 조건에 맞는 후기가 없어요.
      <button type="button" class="link" @click="clear">조건 지우기</button>
    </template>
    <template v-else>아직 후기가 없어요. 첫 나들이 이야기를 들려주세요.</template>
  </LoadState>
  <h2 class="sr-only">후기 목록</h2>
  <div class="review-grid" :class="{ refreshing: list.slow }" :aria-busy="list.busy">
    <ReviewCard v-for="review in list.result?.results" :key="review.id" :review="review" />
  </div>
  <ListPager v-model="page" :state="list" />
  <p class="fine board-note">
    방문 당시의 개인 경험이에요. 최신 동반 규정은 장소 상세에서 확인해 주세요.
  </p>
</template>
