<script setup>
// 닉네임과 비밀번호를 바꾸고 탈퇴하는 화면
import { inject, ref } from 'vue'
import { useRouter } from 'vue-router'
import { authApi } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'
import { useDogsStore } from '@/stores/dogs'
import { dropDrafts } from '@/utils/draft'
import { reasonOf } from '@/utils/errors'
import { useLoad } from '@/utils/load'
import LoadState from '@/components/common/LoadState.vue'
const auth = useAuthStore(),
  dogs = useDogsStore(),
  router = useRouter()
const notify = inject('notify', () => {})
const nickname = ref(''),
  current = ref(''),
  password = ref(''),
  confirming = ref('')
const me = useLoad(async () => {
  const data = await authApi.me()
  nickname.value = data.nickname
  return data
})
const busy = ref(false),
  errors = ref({})
// 어느 칸이 왜 안 됐는지 그 칸 아래에 알려 준다. 칸을 모르면 기본 칸(field)에 쓴다.
async function send(field, action) {
  if (busy.value) return
  busy.value = true
  errors.value = {}
  try {
    await action()
  } catch (e) {
    const wrong = e.response?.data?.code === 'WRONG_PASSWORD' && field === 'password'
    errors.value = { [wrong ? 'current' : field]: reasonOf(e) }
  } finally {
    busy.value = false
  }
}
const rename = () =>
  send('nickname', async () => {
    me.result = await authApi.rename(nickname.value)
    notify('닉네임을 바꿨어요')
  })
const changePassword = () =>
  send('password', async () => {
    await auth.changePassword(current.value, password.value)
    current.value = password.value = ''
    notify('비밀번호를 바꿨어요')
  })
function withdraw() {
  if (!confirm('정말 탈퇴할까요? 지운 정보는 되돌릴 수 없어요.')) return
  send('confirming', async () => {
    await authApi.withdraw(confirming.value)
    auth.clear()
    dogs.list = []
    dropDrafts()
    await router.replace('/')
    notify('탈퇴했어요')
  })
}
</script>
<template>
  <div class="form-page stack">
    <div class="heading">
      <h1>내 계정</h1>
      <p class="sub">{{ me.result?.email }}</p>
    </div>
    <LoadState :state="me" />
    <template v-if="me.result">
      <form class="card stack" @submit.prevent="rename">
        <h2>닉네임</h2>
        <label
          >닉네임<input
            v-model.trim="nickname"
            name="nickname"
            required
            maxlength="20"
            autocomplete="nickname"
            :aria-invalid="!!errors.nickname"
            aria-describedby="nickname-error"
          /><small id="nickname-error" class="error" role="alert">{{
            errors.nickname
          }}</small></label
        >
        <p class="fine">후기와 댓글, 커뮤니티에 이 이름으로 보여요.</p>
        <button class="primary" :disabled="busy">닉네임 바꾸기</button>
      </form>
      <form class="card stack" @submit.prevent="changePassword">
        <h2>비밀번호</h2>
        <input
          type="text"
          class="sr-only"
          autocomplete="username"
          tabindex="-1"
          aria-hidden="true"
          readonly
          :value="me.result.email"
        />
        <label
          >지금 비밀번호<input
            v-model="current"
            name="current-password"
            type="password"
            required
            autocomplete="current-password"
            :aria-invalid="!!errors.current"
            aria-describedby="current-error"
          /><small id="current-error" class="error" role="alert">{{ errors.current }}</small></label
        >
        <label
          >새 비밀번호<input
            v-model="password"
            name="new-password"
            type="password"
            required
            minlength="8"
            placeholder="8자 이상"
            autocomplete="new-password"
            :aria-invalid="!!errors.password"
            aria-describedby="password-error"
          /><small id="password-error" class="error" role="alert">{{
            errors.password
          }}</small></label
        >
        <p class="fine">바꾸면 다른 기기에서는 로그아웃돼요.</p>
        <button class="primary" :disabled="busy">비밀번호 바꾸기</button>
      </form>
      <form class="card stack" @submit.prevent="withdraw">
        <h2>회원 탈퇴</h2>
        <p class="fine">
          강아지 정보와 저장한 코스, 커뮤니티에 공개한 내 코스가 지워지고 되돌릴 수 없어요. 후기와
          댓글, 추천 코스는 ‘탈퇴한 사용자’ 이름으로 남아요.
        </p>
        <label
          >비밀번호 확인<input
            v-model="confirming"
            name="withdraw-password"
            type="password"
            required
            autocomplete="off"
            :aria-invalid="!!errors.confirming"
            aria-describedby="confirming-error"
          /><small id="confirming-error" class="error" role="alert">{{
            errors.confirming
          }}</small></label
        >
        <button class="outline" :disabled="busy">탈퇴하기</button>
      </form>
    </template>
  </div>
</template>
