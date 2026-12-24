import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { messageOf } from '@/utils/errors'

/**
 * 화면에 필요한 자료를 받고 조건이 바뀌면 다시 받는다. 받는 동안 이전 결과는 그대로 두고
 * 늦게 온 이전 응답은 버린다. 400ms가 지나야 기다린다고 알린다(slow).
 * 없는 자료(404)는 다시 불러와도 없으므로 따로 알린다(missing).
 */
export function useLoad(request, conditions = () => ({})) {
  const state = reactive({
    result: null,
    error: '',
    missing: false,
    busy: false,
    slow: false,
    reload,
  })
  const tries = ref(0)
  function reload() {
    tries.value++
  }
  watch(
    [conditions, tries],
    async ([params], _, cleanup) => {
      let stale = false
      const timer = setTimeout(() => (state.slow = true), 400)
      cleanup(() => {
        stale = true
        clearTimeout(timer)
      })
      state.busy = true
      state.error = ''
      state.missing = false
      try {
        const result = await request(params)
        if (!stale) state.result = result
      } catch (e) {
        if (!stale) {
          state.error = messageOf(e)
          state.missing = e.response?.status === 404
        }
      } finally {
        clearTimeout(timer)
        if (!stale) state.busy = state.slow = false
      }
    },
    // 다른 화면으로 떠나면서 주소의 조건이 사라질 때는 다시 받지 않는다(post).
    { immediate: true, flush: 'post' },
  )
  return state
}

/** 고른 조건과 쪽수를 주소에 적어 둔다. 새로고침하거나 상세에서 돌아와도 그대로 이어진다. */
export function useConditions() {
  const route = useRoute(),
    router = useRouter()
  const write = (values) => router.replace({ query: { ...route.query, ...values } })
  // 조건을 바꾸면 첫 쪽부터 다시 본다.
  const condition = (name, base = '') =>
    computed({
      get: () => route.query[name] ?? base,
      set: (value) => write({ page: undefined, [name]: value === base ? undefined : value }),
    })
  const page = computed({
    get: () => Number(route.query.page) || 1,
    set: (number) => write({ page: number }),
  })
  return { condition, page, reset: () => router.replace({ query: {} }) }
}

/** 목록 위에 쓰는 개수. 아직 모를 때는 0이라고 쓰지 않고 비워 둔다. */
export const countOf = ({ result }) => (result ? result.count + '개' : '')
