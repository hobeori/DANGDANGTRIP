<script setup>
// 다녀온 내 코스를 커뮤니티에 공개하는 양식
import { inject, reactive } from 'vue'
import { useRoute } from 'vue-router'
import { coursePostsApi } from '@/api/community'
import { coursesApi } from '@/api/courses'
import { useDogsStore } from '@/stores/dogs'
import { longDate } from '@/utils/date'
import { useGaps, useSubmit } from '@/utils/form'
import { useLoad } from '@/utils/load'
import { today } from '@/utils/trip'
import BackLink from '@/components/common/BackLink.vue'
import DogChoices from '@/components/common/DogChoices.vue'
import LoadState from '@/components/common/LoadState.vue'
const dogs = useDogsStore()
const notify = inject('notify', () => {})
const asked = Number(useRoute().query.course)
const form = reactive({ course_id: null, intro: '', dogs: [] })
const past = useLoad(async () => {
  const [{ results }] = await Promise.all([coursesApi.list({ status: 'past' }), dogs.load()])
  // 내 코스에서 골라 온 코스가 첫 쪽에 없으면 따로 받는다.
  if (asked && !results.some(({ id }) => id === asked))
    results.unshift(await coursesApi.detail(asked))
  const open = results.filter((course) => !course.post_id && course.visit_date < today())
  form.course_id = open.find(({ id }) => id === asked)?.id ?? null
  return { results: open }
})
const gaps = useGaps(() => [
  [!form.course_id, '공개할 코스를 골라 주세요.', '[name=course]'],
  [!form.dogs.length, '함께 간 강아지를 골라 주세요.', '[name=dogs], .register-dog'],
])
const publishing = useSubmit(async () => {
  const { id } = await coursePostsApi.create(form)
  notify('커뮤니티에 공개했어요')
  return '/community/courses/' + id
})
</script>
<template>
  <div class="form-page">
    <BackLink to="/community/courses">바로 담는 코스</BackLink>
    <div class="heading">
      <h1>내 코스 공개하기</h1>
      <p class="sub">다녀온 코스를 공개하면 다른 보호자가 같은 순서로 담아 갈 수 있어요.</p>
    </div>
    <LoadState :state="past">
      공개할 수 있는 지난 코스가 없어요. 방문일이 지난 내 코스만 공개할 수 있어요.
      <RouterLink class="link" to="/my/courses?status=past">지난 코스 보기</RouterLink>
    </LoadState>
    <form
      v-if="past.result?.results.length"
      class="card stack"
      @submit.prevent="gaps.stop($event) || publishing.submit()"
    >
      <fieldset class="course-choices">
        <legend>공개할 코스</legend>
        <label v-for="course in past.result.results" :key="course.id" class="course-choice">
          <input v-model="form.course_id" type="radio" name="course" :value="course.id" />
          <strong>{{ course.title }}</strong>
          <span class="fine">{{ longDate(course.visit_date) }}</span>
          <span class="fine stops-line">
            <span v-for="item in course.items" :key="item.order">{{ item.place.name }}</span>
          </span>
        </label>
      </fieldset>
      <DogChoices v-model="form.dogs" />
      <label
        >한 줄 소개 <span class="fine">{{ form.intro.length }} / 60 · 선택</span>
        <input
          v-model.trim="form.intro"
          name="intro"
          maxlength="60"
          placeholder="나 콩이, 파주 다녀왔개!"
        />
      </label>
      <p class="fine">
        닉네임과 코스 이름, 방문일과 장소, 강아지의 이름과 몸무게가 공개돼요. 언제든 내릴 수 있어요.
      </p>
      <p :class="gaps.hint ? 'error' : 'sr-only'" role="alert">{{ gaps.hint }}</p>
      <button class="primary" :disabled="publishing.busy">커뮤니티에 공개하기</button>
      <p v-if="publishing.error" class="error" role="alert">{{ publishing.error }}</p>
    </form>
  </div>
</template>
