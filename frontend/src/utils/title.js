import { watchEffect } from 'vue'

const HOME = '댕댕트립 · 반려견과 함께하는 하루'

/** 브라우저 탭과 방문 기록에서 화면을 구분할 수 있게 이름을 붙인다. */
export function setTitle(name) {
  document.title = name ? name + ' · 댕댕트립' : HOME
}

/** 장소나 코스처럼 자료를 받아야 아는 이름은 받은 뒤에 붙인다. */
export function useTitle(name) {
  watchEffect(() => name() && setTitle(name()))
}
