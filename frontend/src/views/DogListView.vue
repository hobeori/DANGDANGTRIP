<script setup>
import { computed, inject, onMounted, ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { dogsApi } from '@/api/dogs'
import { useDogsStore } from '@/stores/dogs'
import { messageOf, safeNext } from '@/utils/errors'
import { SIZE_LABEL, sizeClass } from '@/utils/size'
import { photoOf } from '@/utils/photo'
import DogAvatar from '@/components/common/DogAvatar.vue'
import DogPhotoField from '@/components/common/DogPhotoField.vue'
const route = useRoute(),
  router = useRouter()
const dogs = useDogsStore()
const notify = inject('notify', () => {})
const next = safeNext(route.query?.next)
// 글을 쓰다가 강아지를 등록하러 왔으면 등록한 뒤 그 양식으로 돌려보낸다.
const resume =
  route.path === '/dogs/new' &&
  {
    '/reviews/new': '등록하고 후기 쓰기',
    '/community/courses/new': '등록하고 이어서 쓰기',
    '/community/recommended/new': '등록하고 이어서 쓰기',
  }[next.split('?')[0]]
const id = Number(route.params.dogId)
const initial = () => ({ name: '', weight_kg: '', breed: '', profile: {} })
// photo는 손대지 않았으면 undefined, 새로 골랐으면 파일, 뺐으면 null이다.
const photo = ref(),
  savedPhoto = ref('')
const form = ref(initial()),
  busy = ref(false),
  error = ref(''),
  invalid = ref(false)
const loading = ref(true)
const size = computed(() =>
  form.value.weight_kg >= 0.5 && form.value.weight_kg <= 99.9
    ? sizeClass(form.value.weight_kg)
    : undefined,
)
onMounted(async () => {
  dogs.list = []
  try {
    await dogs.load()
    if (route.params.dogId) {
      const d = dogs.list.find((d) => d.id === id)
      if (!d) {
        invalid.value = true
        error.value = '등록한 강아지를 찾을 수 없어요.'
        return
      }
      form.value = {
        name: d.name,
        weight_kg: d.weight_kg,
        breed: d.breed || '',
        profile: { ...d.profile },
      }
      savedPhoto.value = photoOf(d)
    }
  } catch (e) {
    invalid.value = true
    error.value = messageOf(e)
  } finally {
    loading.value = false
  }
})
async function change(action, to = '/dogs') {
  if (loading.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    await action()
    form.value = initial()
    photo.value = undefined
    if (route.path === '/dogs') await dogs.load()
    else await router.replace(to)
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    busy.value = false
  }
}
function save() {
  const body = { ...form.value, weight_kg: Number(form.value.weight_kg) }
  // 예전에 적은 사진 주소도 사진을 빼거나 바꾸면 함께 지운다.
  if (photo.value !== undefined) delete body.profile.photo_url
  change(
    async () => {
      const saved = await (id ? dogsApi.update(id, body) : dogsApi.create(body))
      try {
        if (photo.value !== undefined) await dogs.savePhoto(saved.id, photo.value)
      } catch {
        // 이름과 몸무게는 이미 저장됐다. 사진만 다시 넣도록 알린다.
        notify('강아지 정보는 저장했지만 사진은 올리지 못했어요. 수정에서 다시 넣어 주세요.')
      }
    },
    resume ? next : undefined,
  )
}
function remove(dog) {
  if (confirm(dog.name + ' 프로필을 삭제할까요? 기존 후기에 기록한 이름과 몸무게는 그대로 남아요.'))
    change(() => dogsApi.remove(dog.id))
}
</script>
<template>
  <div class="columns">
    <section class="stack">
      <h1>내 강아지</h1>
      <p class="sub">
        방문 후기에 함께 간 강아지를 기록할 수 있어요. 코스 추천에는 프로필이 필요하지 않아요.
      </p>
      <p role="status" :class="{ 'sr-only': !loading }">
        {{ loading ? '프로필을 불러오고 있어요.' : '' }}
      </p>
      <p v-if="!loading && !dogs.list.length && !invalid" class="note">
        아직 등록한 강아지가 없어요. 이름과 몸무게를 입력해 보세요.
      </p>
      <h2 v-if="dogs.list.length" class="sr-only">등록한 강아지</h2>
      <article
        class="card actions dog-card"
        :class="{ selected: dog.id === id }"
        v-for="dog in dogs.list"
        :key="dog.id"
      >
        <DogAvatar :photo="photoOf(dog)" :size="dog.size_class" />
        <div class="dog-about">
          <h3>{{ dog.name }} · {{ dog.weight_kg }}kg · {{ SIZE_LABEL[dog.size_class] }}</h3>
          <p class="fine">{{ dog.breed }} {{ dog.profile?.personality }}</p>
        </div>
        <div class="actions">
          <button
            type="button"
            class="outline"
            :aria-current="id === dog.id ? 'page' : undefined"
            @click="router.push('/dogs/' + dog.id + '/edit')"
          >
            {{ id === dog.id ? '수정 중' : '수정' }}
          </button>
          <button type="button" class="link" :disabled="busy" @click="remove(dog)">삭제</button>
        </div>
      </article>
      <button v-if="id || invalid" class="outline" @click="router.push('/dogs/new')">
        새 강아지 등록
      </button>
    </section>
    <form class="card stack" @submit.prevent="save">
      <h2>{{ id ? '강아지 수정' : '새 강아지 등록' }} · {{ dogs.list.length }}/10</h2>
      <div class="dog-basics">
        <DogPhotoField
          v-model="photo"
          :saved="savedPhoto"
          :size="size"
          :name="form.name || '강아지'"
          :disabled="loading || busy || invalid"
        />
        <div class="stack">
          <label
            >이름<input
              :disabled="loading || busy || invalid"
              v-model.trim="form.name"
              placeholder="이름"
              required
              maxlength="20"
          /></label>
          <label
            >몸무게(kg)<input
              :disabled="loading || busy || invalid"
              v-model="form.weight_kg"
              placeholder="몸무게(kg)"
              type="number"
              step="0.1"
              min="0.5"
              max="99.9"
              required
          /></label>
          <p class="fine" aria-live="polite">
            크기 · {{ SIZE_LABEL[size] ?? '몸무게 입력 후 계산' }}
          </p>
        </div>
      </div>
      <label
        >견종 (선택)<input
          :disabled="loading || busy || invalid"
          v-model.trim="form.breed"
          maxlength="40"
      /></label>
      <details>
        <summary>나이·성격·소개 추가</summary>
        <div class="stack">
          <label
            >나이<input
              :disabled="loading || busy || invalid"
              type="number"
              min="0"
              v-model="form.profile.age"
          /></label>
          <label
            >성격<input
              :disabled="loading || busy || invalid"
              v-model.trim="form.profile.personality"
          /></label>
          <label
            >소개<textarea
              :disabled="loading || busy || invalid"
              v-model.trim="form.profile.introduction"
            ></textarea>
          </label>
        </div>
      </details>
      <p role="alert" class="error" v-if="error">{{ error }}</p>
      <button
        class="primary"
        type="submit"
        :disabled="loading || busy || invalid || (!id && dogs.list.length >= 10)"
      >
        {{ id ? '수정 저장' : resume || '등록' }}
      </button>
    </form>
  </div>
</template>
