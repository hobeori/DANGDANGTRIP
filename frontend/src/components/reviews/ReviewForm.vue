<script setup>
import { ref, reactive, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useDogsStore } from '@/stores/dogs'
import { placesApi } from '@/api/places'
import { reviewsApi } from '@/api/reviews'
import { today } from '@/utils/trip'
import { reviewDraft } from '@/utils/draft'
import { messageOf, reasonOf } from '@/utils/errors'
import { useGaps } from '@/utils/form'
import DogChoices from '@/components/common/DogChoices.vue'
import DogPills from '@/components/common/DogPills.vue'
import PlacePicker from './PlacePicker.vue'
const route = useRoute(),
  router = useRouter(),
  dogs = useDogsStore()
const edit = route.name === 'review-edit'
const course = route.name === 'review-new' ? Number(route.query.course) || null : null
const place = ref(null),
  snapshot = ref([]),
  loading = ref(true),
  busy = ref(false),
  error = ref(''),
  failed = ref(false)
const initial = () => ({
  visit_date: course ? route.query.date : today(),
  dogs: [],
  area_used: '',
  rating: 0,
  content: '',
})
const form = reactive(initial())
const gaps = useGaps(() => [
  [!place.value, '방문한 장소를 골라 주세요.', '.picker input'],
  [!form.visit_date, '방문일을 골라 주세요.', '[name=visit_date]'],
  [form.visit_date > today(), '방문일은 오늘까지 고를 수 있어요.', '[name=visit_date]'],
  [!edit && !form.dogs.length, '함께 간 강아지를 골라 주세요.', '[name=dogs], .register-dog'],
  [!form.area_used, '이용 구역을 골라 주세요.', '[name=area]'],
  [!form.rating, '별점을 골라 주세요.', '[name=rating]'],
  [!form.content.trim(), '방문 후기를 적어 주세요.', '[name=content]'],
])
// 새로 쓰는 후기는 다른 화면에 다녀오거나 새로고침해도 이어 쓴다.
const draft = edit ? null : reviewDraft(route.fullPath)
const resumed = ref(false)
function resume() {
  const kept = draft.read()
  if (!kept) return
  place.value ??= kept.place
  const mine = (id) => dogs.list.some((dog) => dog.id === id)
  Object.assign(form, kept.form, { dogs: kept.form.dogs.filter(mine) })
  resumed.value = true
}
function restart() {
  if (!route.query.place) place.value = null
  Object.assign(form, initial())
  resumed.value = false
}
watch([form, place], () => {
  if (!draft || loading.value || failed.value) return
  const started = form.dogs.length || form.area_used || form.rating || form.content.trim()
  if (started) draft.save({ form, place: place.value })
  else draft.drop()
})
async function load() {
  loading.value = true
  error.value = ''
  failed.value = false
  try {
    if (edit) {
      const r = await reviewsApi.detail(route.params.reviewId)
      if (!r.is_owner) {
        failed.value = true
        error.value = '작성자만 후기를 수정할 수 있어요.'
        return
      }
      snapshot.value = r.dogs
      place.value = r.place
      for (const k of ['visit_date', 'rating', 'area_used', 'content']) form[k] = r[k]
    } else {
      await dogs.load()
      if (route.query.place) place.value = await placesApi.detail(Number(route.query.place))
      resume()
    }
  } catch (e) {
    failed.value = true
    error.value = messageOf(e)
  } finally {
    loading.value = false
  }
}
onMounted(load)
async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const { rating, area_used, content } = form
    const r = edit
      ? await reviewsApi.update(route.params.reviewId, { rating, area_used, content })
      : await reviewsApi.create({ ...form, place_id: place.value.id, course_id: course })
    draft?.drop()
    await router.replace('/reviews/' + r.id)
  } catch (e) {
    error.value = reasonOf(e)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <form class="card stack review-form" novalidate @submit.prevent="gaps.stop($event) || submit()">
    <p role="status" :class="loading ? 'fine' : 'sr-only'">
      {{ loading ? '방문 정보를 불러오고 있어요.' : '' }}
    </p>
    <p v-if="resumed" class="note">
      쓰던 후기를 이어서 보여 드려요.
      <button type="button" class="link" @click="restart">새로 쓰기</button>
    </p>
    <PlacePicker v-show="!loading && !failed" v-model="place" :locked="!!course || edit" />
    <template v-if="!loading && !failed">
      <label
        >방문일<input
          name="visit_date"
          required
          type="date"
          v-model="form.visit_date"
          :max="today()"
          :readonly="!!course || edit"
      /></label>
      <fieldset v-if="edit">
        <legend>함께 간 강아지</legend>
        <DogPills :dogs="snapshot" />
      </fieldset>
      <DogChoices v-else v-model="form.dogs" />
      <div class="actions between">
        <fieldset>
          <legend>이용 구역</legend>
          <div class="choices">
            <label v-for="(n, k) in { indoor: '실내', outdoor: '야외' }" :key="k"
              ><input type="radio" name="area" v-model="form.area_used" :value="k" />{{ n }}</label
            >
          </div>
        </fieldset>
        <fieldset>
          <legend>
            별점 <span class="fine">{{ form.rating ? form.rating + '점' : '' }}</span>
          </legend>
          <div class="stars-select">
            <label v-for="i in 5" :key="i" :class="{ rated: form.rating >= i }"
              ><input
                type="radio"
                :aria-label="i + '점'"
                name="rating"
                :value="i"
                v-model="form.rating"
              /><span aria-hidden="true">★</span></label
            >
          </div>
        </fieldset>
      </div>
      <label
        >방문 후기 <span class="fine">{{ form.content.length }} / 1,000</span>
        <textarea
          required
          maxlength="1000"
          name="content"
          v-model="form.content"
          rows="4"
          placeholder="어느 구역을 이용했나요? 다른 보호자에게 도움이 될 경험을 들려주세요."
        ></textarea>
      </label>
      <p class="fine">후기에 방문 당시 강아지의 이름과 몸무게, 크기가 공개돼요.</p>
      <p :class="gaps.hint ? 'error' : 'sr-only'" role="alert">{{ gaps.hint }}</p>
      <button class="primary" :disabled="busy">
        {{ busy ? '저장 중…' : edit ? '수정 저장' : '후기 등록' }}
      </button>
    </template>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <button v-if="failed" class="outline" type="button" @click="load">다시 불러오기</button>
  </form>
</template>
