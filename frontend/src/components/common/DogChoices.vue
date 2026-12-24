<script setup>
// 함께 간 강아지 고르기. 후기와 커뮤니티에 올리는 양식이 함께 쓴다. 프로필은 쓰는 화면이 불러온다.
import { useRoute } from 'vue-router'
import { useDogsStore } from '@/stores/dogs'
import { photoOf } from '@/utils/photo'
import { SIZE_LABEL, sizeClass } from '@/utils/size'
import DogAvatar from '@/components/common/DogAvatar.vue'
const chosen = defineModel({ type: Array, required: true })
const route = useRoute(),
  dogs = useDogsStore()
</script>
<template>
  <fieldset>
    <legend>
      함께 간 강아지
      <span class="fine" aria-live="polite">· {{ chosen.length }}마리 선택</span>
    </legend>
    <div v-if="dogs.list.length" class="actions dog-choices">
      <label v-for="d in dogs.list" :key="d.id" class="dog-choice">
        <input type="checkbox" name="dogs" v-model="chosen" :value="d.id" />
        <span class="tick" aria-hidden="true"
          ><svg viewBox="0 0 24 24"><path d="M4 12.5l5 5L20 6.5" /></svg
        ></span>
        <DogAvatar :photo="photoOf(d)" :size="d.size_class ?? sizeClass(d.weight_kg)" />
        <span>{{ d.name }} {{ Number(d.weight_kg) }}kg</span>
        <span class="dog-size">{{ SIZE_LABEL[d.size_class ?? sizeClass(d.weight_kg)] }}</span>
      </label>
    </div>
    <RouterLink
      v-else
      class="link register-dog"
      :to="{ path: '/dogs/new', query: { next: route.fullPath } }"
      >먼저 내 강아지를 등록해 주세요</RouterLink
    >
  </fieldset>
</template>
