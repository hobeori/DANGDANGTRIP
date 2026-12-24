<script setup>
import { computed, ref, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { messageOf } from '@/utils/errors'
import { motionAllowed } from '@/utils/motion'
import { reviewsApi } from '@/api/reviews'
import { useTitle } from '@/utils/title'
import BackLink from '@/components/common/BackLink.vue'
import BurstDots from '@/components/common/BurstDots.vue'
import ReviewCard from '@/components/reviews/ReviewCard.vue'
const route = useRoute(),
  router = useRouter(),
  auth = useAuthStore()
const id = route.params.reviewId
const review = ref(null),
  comments = ref(null),
  page = ref(1),
  busy = ref(false),
  error = ref(''),
  likeError = ref(''),
  heartPop = ref(false),
  dots = ref(0),
  text = ref(''),
  reason = ref(''),
  reporting = ref(false),
  reported = ref(false)
const reportMessage = computed(() =>
  auth.isLoggedIn && !review.value?.is_owner && (review.value?.reported || reported.value)
    ? '신고가 접수됐어요.'
    : '',
)
async function run(fn) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await fn()
  } catch (e) {
    error.value = messageOf(e)
  } finally {
    busy.value = false
  }
}
async function loadComments(p = 1) {
  comments.value = await reviewsApi.comments(id, p)
  page.value = p
  review.value.comment_count = comments.value.count
}
const load = () =>
  run(async () => {
    review.value = await reviewsApi.detail(id)
    await loadComments()
  })
onMounted(load)
useTitle(() => review.value && review.value.place.name + ' 후기')
function add() {
  if (!text.value.trim()) return
  run(async () => {
    await reviewsApi.comment(id, text.value)
    text.value = ''
    await loadComments()
  })
}
function removeComment(key) {
  if (confirm('댓글을 삭제할까요?'))
    run(async () => {
      await reviewsApi.deleteComment(id, key)
      await loadComments(
        comments.value.results.length === 1 ? Math.max(1, page.value - 1) : page.value,
      )
    })
}
function remove() {
  if (confirm('이 후기와 댓글을 삭제할까요?'))
    run(async () => {
      await reviewsApi.remove(id)
      await router.replace('/community/reviews')
    })
}
function like() {
  run(async () => {
    const r = review.value
    const { liked, like_count: count } = r
    likeError.value = ''
    r.liked = !liked
    r.like_count = count + (liked ? -1 : 1)
    heartPop.value = !liked && motionAllowed()
    dots.value = heartPop.value ? dots.value + 1 : 0
    try {
      const { data } = await reviewsApi.like(id, liked)
      // 등록은 최신 개수를 반환하고 취소는 응답 본문이 없다.
      if (data?.like_count != null) r.like_count = data.like_count
    } catch (e) {
      r.liked = liked
      r.like_count = count
      heartPop.value = false
      dots.value = 0
      likeError.value = messageOf(e)
    }
  })
}
function report() {
  run(async () => {
    await reviewsApi.report(id, reason.value)
    reporting.value = false
    reported.value = true
  })
}
</script>
<template>
  <BackLink to="/community/reviews">장소 후기</BackLink>
  <h1 class="heading">방문 후기</h1>
  <p v-if="error" class="error" role="alert">
    {{ error }}
    <button v-if="!review" type="button" class="link" @click="load">다시 불러오기</button>
  </p>
  <span class="sr-only" role="status">{{ reportMessage }}</span>
  <div v-if="review" class="columns">
    <section class="stack">
      <h2 class="sr-only">후기 내용</h2>
      <ReviewCard :review="review" full />
      <p class="fine">방문 당시의 개인 경험이에요. 최신 동반 규정은 장소 상세에서 확인해 주세요.</p>
      <div v-if="review.is_owner" class="actions">
        <RouterLink :to="'/reviews/' + id + '/edit'" class="outline">후기 수정</RouterLink>
        <button class="link" :disabled="busy" @click="remove">삭제</button>
      </div>
      <div v-else-if="auth.isLoggedIn" class="actions">
        <button
          type="button"
          class="outline like-button"
          :aria-disabled="busy"
          :aria-pressed="review.liked"
          :aria-describedby="likeError ? 'like-error' : undefined"
          @click="like"
        >
          <span class="heart">
            <svg
              width="20"
              height="20"
              viewBox="0 0 24 24"
              aria-hidden="true"
              :class="{ 'heart-pop': heartPop }"
              @animationend.self="heartPop = false"
            >
              <path
                d="M12 20.5C9 18 2.5 13.5 2.5 8.3a5.3 5.3 0 0 1 9.5-3.1 5.3 5.3 0 0 1 9.5 3.1C21.5 13.5 15 18 12 20.5Z"
                stroke-width="1.8"
                stroke-linejoin="round"
              />
            </svg>
            <BurstDots v-if="dots" :key="dots" />
          </span>
          좋아요 {{ review.like_count }}
        </button>
        <span id="like-error" role="alert" :class="likeError ? 'error' : 'sr-only'">{{
          likeError
        }}</span>
        <span class="fine" aria-hidden="true" v-if="reportMessage">{{ reportMessage }}</span>
        <button class="link" v-else @click="reporting = !reporting">
          {{ reporting ? '취소' : '신고' }}
        </button>
      </div>
      <form v-if="reporting" class="stack" @submit.prevent="report">
        <label>신고 사유<input maxlength="300" required v-model.trim="reason" /></label>
        <button class="outline" :disabled="busy || !reason">신고 접수</button>
      </form>
    </section>
    <section class="card stack">
      <h2>댓글 {{ review.comment_count }}</h2>
      <form v-if="auth.isLoggedIn" class="stack" @submit.prevent="add">
        <label
          >댓글 쓰기 <span class="fine">{{ text.length }} / 300</span
          ><textarea maxlength="300" v-model="text" required rows="3"></textarea>
        </label>
        <button class="primary" :disabled="busy || !text.trim()">댓글 등록</button>
      </form>
      <RouterLink v-else class="outline" :to="{ path: '/login', query: { next: route.path } }"
        >로그인하고 댓글 쓰기</RouterLink
      >
      <article class="comment" v-for="c in comments?.results" :key="c.id">
        <div class="actions between">
          <strong>{{ c.author.nickname }}</strong>
          <button class="link" v-if="c.is_owner" :disabled="busy" @click="removeComment(c.id)">
            댓글 삭제
          </button>
        </div>
        <p class="raw">{{ c.content }}</p>
      </article>
      <div class="actions" v-if="comments?.count > 20">
        <button
          class="outline"
          :disabled="busy || !comments.previous"
          @click="run(() => loadComments(page - 1))"
        >
          이전
        </button>
        {{ page }}
        <button
          class="outline"
          :disabled="busy || !comments.next"
          @click="run(() => loadComments(page + 1))"
        >
          다음
        </button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.like-button {
  font-variant-numeric: tabular-nums;
}
.heart {
  position: relative;
  display: grid;
}
.like-button svg {
  fill: none;
  stroke: var(--muted);
}
.like-button[aria-pressed='true'] svg {
  fill: var(--heart);
  stroke: var(--heart);
}
.heart-pop {
  animation: heart-pop var(--dur-2) var(--ease-out) 1;
}
@keyframes heart-pop {
  50% {
    transform: scale(1.18);
  }
}
</style>
