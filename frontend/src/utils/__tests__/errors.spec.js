import { describe, it, expect } from 'vitest'

import { messageOf, safeNext } from '../errors'

describe('오류 문구', () => {
  it('code에 맞는 문구를 고른다', () => {
    const err = { response: { data: { code: 'WEIGHT_OUT_OF_RANGE', message: '서버 문구' } } }
    expect(messageOf(err)).toContain('0.5~99.9kg')
  })
  it('모르는 code면 서버가 준 message를 쓴다', () => {
    expect(messageOf({ response: { data: { code: 'NEW_CODE', message: '새 문구' } } })).toBe(
      '새 문구',
    )
  })
  it('서버 응답 자체가 없으면(네트워크 오류) 기본 문구', () => {
    expect(messageOf(new Error('?'))).toBe('잠시 뒤에 다시 시도해 주세요.')
    expect(messageOf({ code: 'ERR_NETWORK' })).toContain('인터넷 연결')
  })
  it.each([
    [41.2, '42초'],
    [60, '1분'],
    [130, '3분'],
    [7200, '2시간'],
    [undefined, '잠시'],
  ])('횟수 제한은 %s초를 %s 뒤로 알려 준다', (wait_seconds, text) => {
    const data = { code: 'THROTTLED', detail: { wait_seconds } }
    expect(messageOf({ response: { data } })).toBe(
      `요청이 너무 많아요. ${text} 뒤에 다시 해 주세요.`,
    )
  })
})

describe('로그인 뒤 돌아갈 주소', () => {
  it.each([
    ['/dogs', '/dogs'],
    ['/courses/new?x=1', '/courses/new?x=1'],
    ['https://evil.example', '/'],
    ['//evil.example', '/'],
    [undefined, '/'],
    [['/a', '/b'], '/'],
  ])('%j → %j', (input, expected) => {
    expect(safeNext(input)).toBe(expected)
  })
})
