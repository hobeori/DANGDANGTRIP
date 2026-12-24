<script setup>
// 추천 코스 올리기와 수정. 함께 가 본 곳을 2~5곳 골라 순서를 정한다.
import { computed, inject, nextTick, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { recommendedApi } from '@/api/community'
import { coursesApi } from '@/api/courses'
import { useDogsStore } from '@/stores/dogs'
import { placeAt } from '@/utils/community'
import { useGaps, useSubmit } from '@/utils/form'
import { josa } from '@/utils/josa'
import { useLoad } from '@/utils/load'
import { locationOf } from '@/utils/place'
import BackLink from '@/components/common/BackLink.vue'
import DogChoices from '@/components/common/DogChoices.vue'
import DogPills from '@/components/common/DogPills.vue'
import KindTile from '@/components/common/KindTile.vue'
import LoadState from '@/components/common/LoadState.vue'
import PlacePicker from '@/components/reviews/PlacePicker.vue'
const LEAST = 2,
  MOST = 5
const { id } = useRoute().params
const dogs = useDogsStore()
const notify = inject('notify', () => {})
const form = reactive({ title: '', content: '', dogs: [] })
const places = ref([]),
  visited = ref([])
const source = useLoad(async () => {
  const [past, course] = await Promise.all([
    coursesApi.list({ status: 'past' }),
    id ? recommendedApi.detail(id) : { is_owner: true },
    dogs.load(),
  ])
  // 지난 코스에서 들른 곳은 이름을 다시 찾지 않고 바로 넣을 수 있게 보여 준다.
  const items = past.results.flatMap((trip) => trip.items)
  visited.value = [...new Map(items.map((item) => [item.place.id, placeAt(item)])).values()]
  if (id) {
    Object.assign(form, { title: course.title, content: course.content })
    places.value = course.stops.map((stop) => stop.place)
  }
  return course
})
const chosen = (place) => places.value.some((picked) => picked.id === place.id)
const suggestions = computed(() => visited.value.filter((place) => !chosen(place)).slice(0, 8))
const gaps = useGaps(() => [
  [!form.title, '코스 이름을 적어 주세요.', '[name=title]'],
  [places.value.length < LEAST, `가 본 곳을 ${LEAST}곳 이상 골라 주세요.`, '.picker input'],
  [!id && !form.dogs.length, '함께 간 강아지를 골라 주세요.', '[name=dogs], .register-dog'],
])

const rows = ref(null),
  notice = ref('')
// 누른 버튼이 사라지면 바뀐 줄의 첫 버튼으로 포커스를 옮긴다.
async function focusRow(index) {
  await nextTick()
  rows.value.children[index]?.querySelector('button').focus()
}
function add(place) {
  if (!place) return
  if (chosen(place)) {
    notice.value = josa(place.name, '은') + ' 이미 넣었어요.'
    return
  }
  places.value.push(place)
  notice.value = `${josa(place.name, '을')} ${places.value.length}번째로 넣었어요.`
  focusRow(places.value.length - 1)
}
async function move({ currentTarget: button }, index, step) {
  const to = index + step
  if (to < 0 || to >= places.value.length) return
  const [place] = places.value.splice(index, 1)
  places.value.splice(to, 0, place)
  notice.value = `${josa(place.name, '을')} ${to + 1}번째로 옮겼어요.`
  await nextTick()
  button.focus()
}
function drop(index) {
  const [place] = places.value.splice(index, 1)
  notice.value = josa(place.name, '을') + ' 뺐어요.'
  focusRow(Math.min(index, places.value.length - 1))
}
const saving = useSubmit(async () => {
  const body = { title: form.title, content: form.content, places: places.value.map((p) => p.id) }
  const course = id
    ? await recommendedApi.update(id, body)
    : await recommendedApi.create({ ...body, dogs: form.dogs })
  notify(id ? '추천 코스를 수정했어요' : '추천 코스를 올렸어요')
  return '/community/recommended/' + course.id
})
</script>
<template>
  <div class="form-page">
    <BackLink :to="'/community/recommended' + (id ? '/' + id : '')">보호자들의 추천 코스</BackLink>
    <div class="heading">
      <h1>{{ id ? '추천 코스 수정' : '추천 코스 올리기' }}</h1>
      <p class="sub">우리 개랑 직접 가 본 곳을 {{ LEAST }}곳에서 {{ MOST }}곳까지 골라 주세요.</p>
    </div>
    <LoadState :state="source" />
    <p v-if="source.result && !source.result.is_owner" class="note">
      작성자만 추천 코스를 수정할 수 있어요.
    </p>
    <form
      v-else-if="source.result"
      class="card stack"
      novalidate
      @submit.prevent="gaps.stop($event) || saving.submit()"
    >
      <label
        >코스 이름<input
          v-model.trim="form.title"
          name="title"
          required
          maxlength="50"
          placeholder="콩이랑 갈 수 있었던 곳"
      /></label>
      <fieldset class="stack">
        <legend>
          가 본 곳 <span class="fine">{{ places.length }} / {{ MOST }}</span>
        </legend>
        <ol v-show="places.length" ref="rows" class="picked">
          <li v-for="(place, index) in places" :key="place.id">
            <KindTile :kind="place.kind" size="stop" />
            <span class="picked-name">
              <strong>{{ place.name }}</strong>
              <span class="fine">{{ locationOf(place) }}</span>
            </span>
            <button
              type="button"
              :aria-label="place.name + ' 위로'"
              :aria-disabled="index === 0"
              @click="move($event, index, -1)"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 15 7-7 7 7" /></svg>
            </button>
            <button
              type="button"
              :aria-label="place.name + ' 아래로'"
              :aria-disabled="index === places.length - 1"
              @click="move($event, index, 1)"
            >
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 9 7 7 7-7" /></svg>
            </button>
            <button type="button" :aria-label="place.name + ' 빼기'" @click="drop(index)">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M18 6 6 18" /></svg>
            </button>
          </li>
        </ol>
        <template v-if="places.length < MOST">
          <div
            v-if="suggestions.length"
            class="prompt-chips"
            role="group"
            aria-label="지난 코스에서"
          >
            <button v-for="place in suggestions" :key="place.id" type="button" @click="add(place)">
              + {{ place.name }}
            </button>
          </div>
          <PlacePicker label="장소 추가" :model-value="null" @update:model-value="add" />
        </template>
        <p class="fine" role="status">{{ notice }}</p>
      </fieldset>
      <fieldset v-if="id">
        <legend>함께 간 강아지</legend>
        <DogPills :dogs="source.result.dogs" />
      </fieldset>
      <DogChoices v-else v-model="form.dogs" />
      <label
        >소개 <span class="fine">{{ form.content.length }} / 300 · 선택</span>
        <textarea
          v-model="form.content"
          name="content"
          rows="4"
          maxlength="300"
          placeholder="어떤 강아지와 가기 좋은지, 무엇을 챙기면 좋은지 알려 주세요."
        ></textarea>
      </label>
      <p v-if="!id" class="fine">닉네임과 강아지의 이름, 몸무게가 함께 공개돼요.</p>
      <p :class="gaps.hint ? 'error' : 'sr-only'" role="alert">{{ gaps.hint }}</p>
      <button class="primary" :disabled="saving.busy">
        {{ id ? '수정 저장' : '추천 코스 올리기' }}
      </button>
      <p v-if="saving.error" class="error" role="alert">{{ saving.error }}</p>
    </form>
  </div>
</template>
