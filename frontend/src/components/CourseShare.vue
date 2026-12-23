<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { coursesApi } from '@/api/courses'
import { messageOf } from '@/utils/errors'
const props = defineProps({ id: { type: String, required: true }, disabled: Boolean })
const token = defineModel({ type: String, default: null })
const router = useRouter()
// 배포 경로와 주소 방식(#)은 라우터가 알고 있다
const link = computed(() => {
  const { href } = router.resolve({ name: 'shared', params: { token: token.value } })
  return new URL(href, window.location.href).href
})
const busy = ref(false),
  message = ref(''),
  error = ref(''),
  field = ref(null)
async function change() {
  if (busy.value || props.disabled) return
  const revoke = !!token.value
  if (revoke && !confirm('공유를 해제하면 기존 링크로 코스를 열 수 없어요. 해제할까요?')) return
  busy.value = true
  error.value = ''
  message.value = ''
  try {
    if (revoke) {
      await coursesApi.revoke(props.id)
      token.value = null
      message.value = '공유를 해제했어요.'
    } else {
      const data = await coursesApi.share(props.id)
      token.value = data.token
    }
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    busy.value = false
  }
}
async function copy() {
  try {
    await navigator.clipboard.writeText(link.value)
    message.value = '공유 링크를 복사했어요.'
  } catch {
    field.value?.select()
    message.value = '선택된 링크를 직접 복사해 주세요.'
  }
}
</script>
<template>
  <section class="card stack">
    <div class="actions between">
      <h2>코스 공유</h2>
      <button class="outline" :disabled="disabled || busy" @click="change">
        {{ token ? '공유 해제' : '공유 링크 만들기' }}
      </button>
    </div>
    <p class="fine">
      링크가 있는 사람은 방문일과 시간, 장소를 볼 수 있어요. 일정을 바꾸면 공유 화면에도 반영돼요.
    </p>
    <div class="actions nowrap" v-if="token">
      <input
        aria-label="공유 링크"
        readonly
        ref="field"
        :value="link"
        @focus="$event.target.select()"
      />
      <button class="primary" :disabled="busy" @click="copy">링크 복사</button>
    </div>
    <span role="status" :class="message ? 'fine' : 'sr-only'">{{ message }}</span>
    <span role="alert" v-if="error" class="error">{{ error }}</span>
  </section>
</template>
