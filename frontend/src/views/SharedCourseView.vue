<script setup>
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { coursesApi } from '@/api/courses'
import { longDate } from '@/utils/date'
import { useLoad } from '@/utils/load'
import { markersOf } from '@/utils/place'
import CourseStops from '@/components/CourseStops.vue'
import LoadState from '@/components/common/LoadState.vue'
import KakaoMap from '@/components/map/KakaoMap.vue'
const route = useRoute()
const shared = useLoad(() => coursesApi.shared(route.params.token))
const plan = computed(() => shared.result)
const selected = ref(),
  hovered = ref()
</script>
<template>
  <div class="heading">
    <h1>공유받은 댕댕 코스</h1>
  </div>
  <div v-if="shared.missing" class="note" role="alert">
    공유가 해제됐거나 주소가 올바르지 않아요. <RouterLink class="link" to="/">홈으로</RouterLink>
  </div>
  <div v-else-if="plan" class="columns">
    <section class="stack">
      <h2>{{ longDate(plan.visit_date) }} 나들이</h2>
      <p class="fine">방문 전 장소 상세에서 최신 동반 규정을 확인해 주세요.</p>
      <CourseStops
        v-model:selected="selected"
        v-model:hovered="hovered"
        :items="plan.items"
        :date="plan.visit_date"
      />
    </section>
    <aside class="stack">
      <KakaoMap
        :markers="markersOf(plan.items)"
        :selected="selected"
        :hovered="hovered"
        course
        @select="selected = $event"
      />
      <RouterLink class="outline" to="/">내 나들이 계획하기</RouterLink>
    </aside>
  </div>
  <LoadState v-else :state="shared" />
</template>
