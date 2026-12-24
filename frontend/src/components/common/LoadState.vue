<script setup>
// useLoad로 받는 자료의 대기·실패·빈 결과 안내. 비었을 때의 문장은 쓰는 화면이 정한다.
defineProps({ state: { type: Object, required: true } })
</script>
<template>
  <p role="status" :class="state.slow ? 'fine' : 'sr-only'">
    {{ state.slow ? '불러오고 있어요.' : '' }}
  </p>
  <p v-if="state.error" class="error" role="alert">
    {{ state.error }}
    <button v-if="!state.missing" type="button" class="link" @click="state.reload">
      다시 불러오기
    </button>
  </p>
  <div v-else-if="state.result?.results?.length === 0" class="note"><slot /></div>
</template>
