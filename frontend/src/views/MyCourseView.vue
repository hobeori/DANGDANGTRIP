<script setup>
import { computed, ref, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { coursesApi } from '@/api/courses'
import { longDate } from '@/utils/date'
import { messageOf } from '@/utils/errors'
import { useSlidingPill } from '@/utils/motion'
import { placeAt, postLink } from '@/utils/community'
import PlacePhoto from '@/components/common/PlacePhoto.vue'
const route = useRoute(),
  router = useRouter()
const status = computed(() => (route.query.status === 'past' ? 'past' : 'upcoming'))
const page = computed(() => Number(route.query.page || 1))
const result = ref(null),
  error = ref(''),
  loadingNotice = ref('')
const retry = ref(0)
const tablist = ref(null)
const selectedTab = '[aria-selected="true"]'
useSlidingPill(tablist, selectedTab, status)

const fan = (index, count) => {
  const offset = index - (count - 1) / 2
  return { '--o': offset, '--d': Math.abs(offset), zIndex: count - index }
}

function go(page) {
  router.replace({ query: { status: status.value, page } })
}
async function toggle(next = status.value === 'past' ? 'upcoming' : 'past') {
  // 탭마다 목록 길이가 달라 전환할 때는 첫 페이지부터 조회한다.
  await router.replace({ query: { status: next } })
  await nextTick()
  tablist.value?.querySelector(selectedTab)?.focus()
}
watch(
  [status, page, retry],
  async (_, __, cleanup) => {
    let ignore = false
    loadingNotice.value = ''
    const timer = setTimeout(() => (loadingNotice.value = '코스를 불러오고 있어요.'), 400)
    cleanup(() => {
      clearTimeout(timer)
      ignore = true
    })
    error.value = ''
    result.value = null
    try {
      const data = await coursesApi.list({ status: status.value, page: page.value })
      if (!ignore) result.value = data
    } catch (e) {
      if (!ignore) error.value = messageOf(e)
    } finally {
      clearTimeout(timer)
      if (!ignore) loadingNotice.value = ''
    }
  },
  { immediate: true },
)
</script>
<template>
  <section class="stack">
    <h1>내 코스</h1>
    <div
      ref="tablist"
      role="tablist"
      class="tabs"
      aria-label="나들이 일정"
      @keydown.left.prevent="toggle()"
      @keydown.home.prevent="toggle('upcoming')"
      @keydown.end.prevent="toggle('past')"
      @keydown.right.prevent="toggle()"
    >
      <button
        v-for="(name, key) in { upcoming: '예정 코스', past: '지난 코스' }"
        role="tab"
        :id="'my-courses-tab-' + key"
        :key="key"
        :aria-selected="status === key"
        :tabindex="key === status ? 0 : -1"
        aria-controls="my-courses-panel"
        @click="toggle(key)"
      >
        {{ name }}
      </button>
    </div>
    <p role="status" :class="loadingNotice ? 'fine' : 'sr-only'">{{ loadingNotice }}</p>
    <div
      id="my-courses-panel"
      class="stack"
      role="tabpanel"
      :aria-labelledby="'my-courses-tab-' + status"
      :aria-busy="!result && !error"
    >
      <p v-if="error" class="error" role="alert">
        {{ error }}
        <button type="button" class="link" @click="retry++">다시 불러오기</button>
      </p>
      <p v-if="result?.count === 0 && status === 'past'" class="note">
        아직 지난 코스가 없어요. 방문일이 지나면 이곳에서 장소별 후기를 쓸 수 있어요.
      </p>
      <p class="note" v-else-if="result?.count === 0">
        아직 저장된 코스가 없어요. <RouterLink class="link" to="/">나들이 계획하기</RouterLink>
      </p>
      <article class="card stack trip-card" v-for="c in result?.results" :key="c.id">
        <div class="photo-fan" aria-hidden="true">
          <PlacePhoto
            v-for="(i, n) in c.items"
            :key="i.order"
            :place="placeAt(i)"
            size="sm"
            :style="fan(n, c.items.length)"
          />
        </div>
        <div class="actions between">
          <time class="place-label" :datetime="c.visit_date">{{ longDate(c.visit_date) }}</time>
          <span class="fine">방문지 {{ c.items.length }}곳</span>
        </div>
        <h2>
          <RouterLink :to="'/courses/' + c.id">{{ c.title }}</RouterLink>
        </h2>
        <ol class="course-stops" :class="{ past: status === 'past' }">
          <li v-for="i in c.items" :key="i.order">
            <span class="stop-title"
              ><time>{{ i.time }}</time> {{ i.place.name }}</span
            >
            <RouterLink
              v-if="i.review_id"
              class="link"
              :aria-label="i.place.name + ' 후기 씀, 내 후기 보기'"
              :to="'/reviews/' + i.review_id"
              >후기 씀</RouterLink
            >
            <RouterLink
              v-else-if="status === 'past'"
              class="outline"
              :aria-label="i.place.name + ' 후기 쓰기'"
              :to="{
                path: '/reviews/new',
                query: { course: c.id, place: i.place.id, date: c.visit_date },
              }"
              >후기 쓰기</RouterLink
            >
          </li>
        </ol>
        <RouterLink v-if="status === 'past'" class="link" :to="postLink(c)">{{
          c.post_id ? '공개한 코스 보기' : '커뮤니티에 공개하기'
        }}</RouterLink>
      </article>
      <div class="actions" v-if="result?.count > 20">
        <button class="outline" :disabled="!result.previous" @click="go(page - 1)">이전</button>
        <button class="outline" :disabled="!result.next" @click="go(page + 1)">다음</button>
      </div>
    </div>
  </section>
</template>
