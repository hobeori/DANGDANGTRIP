<script setup>
// 보호자들의 추천 코스 상세
import { computed, inject, ref } from 'vue'
import { useRoute } from 'vue-router'
import { recommendedApi } from '@/api/community'
import { useSubmit, vArrived } from '@/utils/form'
import { useLoad } from '@/utils/load'
import { markersOf } from '@/utils/place'
import { useTitle } from '@/utils/title'
import CourseStops from '@/components/CourseStops.vue'
import BackLink from '@/components/common/BackLink.vue'
import DogPills from '@/components/common/DogPills.vue'
import LoadState from '@/components/common/LoadState.vue'
import FavoriteButton from '@/components/community/FavoriteButton.vue'
import KakaoMap from '@/components/map/KakaoMap.vue'
const { id } = useRoute().params
const notify = inject('notify', () => {})
const post = useLoad(() => recommendedApi.detail(id))
const course = computed(() => post.result)
useTitle(() => course.value?.title)
const selected = ref(),
  hovered = ref()
const removal = useSubmit(async () => {
  await recommendedApi.remove(id)
  notify('추천 코스를 삭제했어요')
  return '/community/recommended'
})
function remove() {
  if (confirm('이 추천 코스를 삭제할까요?')) removal.submit()
}
</script>
<template>
  <BackLink to="/community/recommended">보호자들의 추천 코스</BackLink>
  <LoadState :state="post" />
  <template v-if="course">
    <div class="actions between heading page-head">
      <div>
        <h1 v-arrived>{{ course.title }}</h1>
        <p class="sub">{{ course.author.nickname }} · 가 본 곳 {{ course.stops.length }}곳</p>
        <DogPills :dogs="course.dogs" />
      </div>
      <div class="actions">
        <template v-if="course.is_owner">
          <RouterLink class="outline" :to="`/community/recommended/${id}/edit`">수정</RouterLink>
          <button type="button" class="link" :disabled="removal.busy" @click="remove">삭제</button>
        </template>
        <FavoriteButton :course="course" />
      </div>
    </div>
    <p v-if="removal.error" class="error" role="alert">{{ removal.error }}</p>
    <div class="columns">
      <section class="stack">
        <p v-if="course.content" class="raw post-content">{{ course.content }}</p>
        <CourseStops v-model:selected="selected" v-model:hovered="hovered" :items="course.stops" />
        <p class="fine">보호자의 개인 경험이에요. 최신 동반 규정은 장소 상세에서 확인해 주세요.</p>
      </section>
      <aside class="stack">
        <KakaoMap
          :markers="markersOf(course.stops)"
          :selected="selected"
          :hovered="hovered"
          course
          @select="selected = $event"
        />
      </aside>
    </div>
  </template>
</template>
