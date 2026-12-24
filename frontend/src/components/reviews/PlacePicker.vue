<script setup>
import { ref, watch } from 'vue'
import { placesApi } from '@/api/places'
import { messageOf } from '@/utils/errors'
const selected = defineModel({ type: Object, default: null })
defineProps({ locked: Boolean, label: { type: String, default: '방문 장소' } })
const query = ref(''),
  options = ref([]),
  info = ref('')
watch(query, (q, _, cleanup) => {
  options.value = []
  info.value = ''
  if (!q.trim()) return
  let active = true
  const timer = setTimeout(async () => {
    try {
      const data = await placesApi.list({ q: q.trim(), status: 'ok,check,no' })
      if (!active) return
      options.value = data.results
      if (!data.count) info.value = '일치하는 장소가 없어요. 이름을 다시 확인해 주세요.'
    } catch (e) {
      if (active) info.value = messageOf(e)
    }
  }, 240)
  cleanup(() => {
    active = false
    clearTimeout(timer)
  })
})
function choose(place) {
  selected.value = place
  query.value = ''
}
</script>
<template>
  <div class="picker">
    <div v-if="selected" class="actions between">
      <strong>{{ label }} · {{ selected.name }}</strong>
      <button type="button" class="link" v-if="!locked" @click="choose(null)">선택 해제</button>
    </div>
    <label v-else-if="!locked"
      >{{ label }}<!-- 이름을 적다가 Enter를 눌러도 감싼 양식을 보내지 않는다. --><input
        type="search"
        v-model="query"
        placeholder="이름이나 동네로 검색"
        autocomplete="off"
        @keydown.enter.prevent
    /></label>
    <p role="status" :class="info ? 'fine' : 'sr-only'">{{ info }}</p>
    <div class="picker-options" v-if="options.length">
      <button class="link" type="button" v-for="p in options" :key="p.id" @click="choose(p)">
        {{ p.name }} · {{ p.sido }} {{ p.sigungu }}
      </button>
    </div>
  </div>
</template>
