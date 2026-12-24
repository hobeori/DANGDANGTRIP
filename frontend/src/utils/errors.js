// region: errors
// 서버가 보내는 오류 code마다 화면에 보여 줄 문구를 정해 둬요 (기획서 6.1, 5.4)
const MESSAGES = {
  TOKEN_INVALID: '이메일이나 비밀번호를 다시 확인해 주세요.',
  EMAIL_TAKEN: '이미 가입된 이메일이에요.',
  WEIGHT_OUT_OF_RANGE: '몸무게는 0.5~99.9kg 사이로 입력해 주세요.',
  DOG_LIMIT: '강아지는 10마리까지 등록할 수 있어요.',
  NOT_OWNER: '내 것이 아니라서 바꿀 수 없어요.',
}

/** 횟수 제한이 풀릴 때까지 남은 시간. 모르면 ‘잠시’라고 쓴다. */
function waitOf(seconds) {
  if (!(seconds > 0)) return '잠시'
  if (seconds < 60) return Math.ceil(seconds) + '초'
  const minutes = Math.ceil(seconds / 60)
  return minutes < 60 ? minutes + '분' : Math.ceil(minutes / 60) + '시간'
}

export function messageOf(error) {
  const data = error?.response?.data
  if (error?.code === 'ERR_NETWORK' && !error.response)
    return '서버에 연결하지 못했어요. 인터넷 연결을 확인해 주세요.'
  if (data?.code === 'THROTTLED')
    return `요청이 너무 많아요. ${waitOf(data.detail?.wait_seconds)} 뒤에 다시 해 주세요.`
  return MESSAGES[data?.code] ?? data?.message ?? '잠시 뒤에 다시 시도해 주세요.'
}

/** 저장하지 못한 이유. 입력을 고쳐야 하면 어느 칸이 왜 안 됐는지 서버의 설명을 그대로 보여 준다. */
export function reasonOf(error) {
  const { status, data } = error?.response ?? {}
  const reasons = status === 400 ? Object.values(data?.detail ?? {}).flat() : []
  return reasons.join(' ') || messageOf(error)
}

/** 로그인 뒤 돌아갈 주소. 우리 사이트 안의 주소(/로 시작)만 허용해요 — 남의 사이트로 보내는 공격을 막아요 */
export function safeNext(next) {
  return typeof next === 'string' &&
    next.startsWith('/') &&
    !next.startsWith('//') &&
    !/[\\\r\n\t]/.test(next)
    ? next
    : '/'
}
// endregion
