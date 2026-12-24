import { computed, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { reasonOf } from '@/utils/errors'

/**
 * send가 저장하거나 지운 뒤 돌려주는 주소로 옮긴다. 실패하면 적은 내용을 그대로 두고
 * 이유를 알려 준다. 두 번 눌러도 한 번만 보낸다.
 */
export function useSubmit(send) {
  const router = useRouter()
  const state = reactive({ busy: false, error: '', submit })
  async function submit() {
    if (state.busy) return
    Object.assign(state, { busy: true, error: '' })
    try {
      await router.replace({ path: await send(), state: { saved: true } })
    } catch (e) {
      state.error = reasonOf(e)
    } finally {
      state.busy = false
    }
  }
  return state
}

/**
 * 등록 버튼을 막아 두는 대신, 눌렀을 때 빠진 칸을 알려 주고 그 칸으로 포커스를 옮긴다.
 * find는 [빠졌는지, 안내, 칸의 선택자]를 화면에 보이는 순서대로 돌려준다.
 */
export function useGaps(find) {
  const asked = ref(false)
  const first = computed(() => find().find(([missing]) => missing))
  const hint = computed(() => (asked.value && first.value?.[1]) || '')
  let form, marked
  const boxOf = (field) => field?.closest('fieldset') ?? field?.closest('label')
  // 버튼 옆의 안내가 화면 밖에 있어도 알 수 있게 빠진 칸 바로 아래에도 쓴다.
  watch(
    hint,
    (text) => {
      marked?.removeAttribute('data-gap')
      marked = text ? boxOf(form.querySelector(first.value[2])) : null
      marked?.setAttribute('data-gap', text)
    },
    { flush: 'post' },
  )
  function stop({ currentTarget }) {
    form = currentTarget
    asked.value = !!first.value
    const field = first.value && form.querySelector(first.value[2])
    // 위에 붙은 메뉴에 가리지 않게 칸을 화면 가운데로 옮긴다.
    field?.focus({ preventScroll: true })
    boxOf(field)?.scrollIntoView?.({ block: 'center' })
    return asked.value
  }
  return reactive({ hint, stop })
}

/** 저장하고 넘어온 화면에서는 사라진 버튼 대신 제목에 포커스를 둔다. */
export const vArrived = {
  mounted(el) {
    if (!history.state?.saved) return
    el.tabIndex = -1
    el.focus()
  },
}
