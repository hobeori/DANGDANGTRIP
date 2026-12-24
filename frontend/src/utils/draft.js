import { readSession } from '@/utils/trip'

const KEY = 'reviewDrafts'
const read = () => readSession(KEY) ?? {}
const write = (drafts) => sessionStorage.setItem(KEY, JSON.stringify(drafts))

/** 쓰던 후기. 어느 나들이의 후기인지 주소로 구분하고 이 탭에만 남긴다. */
export const reviewDraft = (path) => ({
  read: () => read()[path],
  save: (draft) => write({ ...read(), [path]: draft }),
  drop() {
    const drafts = read()
    delete drafts[path]
    write(drafts)
  },
})

/** 로그아웃하면 다음 사람이 볼 수 없게 모두 지운다. */
export const dropDrafts = () => sessionStorage.removeItem(KEY)
