import { expect, it } from 'vitest'
import { areaText, category, directionsTo, locationOf } from '@/utils/place'
import { regionLabel } from '@/utils/trip'

it('장소를 산책·문화·식당·카페 가운데 하나로 부르고 위치는 빈 칸 없이 잇는다', () => {
  expect(category({ kind: 'attraction', tags: ['산책', '문화'] })).toBe('산책')
  expect(category({ kind: 'attraction', tags: ['문화', '실내'] })).toBe('문화')
  expect(category({ kind: 'attraction', tags: ['자연'] })).toBe('산책')
  expect(category({ kind: 'attraction' })).toBe('산책')
  expect(category({ kind: 'restaurant', tags: ['문화'] })).toBe('식당')
  expect(category({ kind: 'cafe', tags: [] })).toBe('카페')
  expect(locationOf({ sido: '경기', sigungu: '파주시' })).toBe('경기 파주시')
  expect(locationOf({ sido: '인천', sigungu: '' })).toBe('인천')
})

it('구역 확인 안내가 따로 있으면 구역 미확인을 되풀이하지 않는다', () => {
  expect(areaText({ area: null }, { badges: ['구역 미확인'] })).toBe('')
  expect(areaText({ area: null }, { badges: [] })).toBe('구역 미확인')
  expect(areaText({ area: 'both' }, { badges: ['시간 미확인'] })).toBe('실내·야외')
  expect(areaText({ area: 'both', area_note: '실내(3층)' })).toBe('실내(3층)')
})

it('시·도나 수도권을 통째로 고른 지역에는 전체를 붙인다', () => {
  expect(regionLabel('수도권')).toBe('수도권 전체')
  expect(regionLabel('서울')).toBe('서울 전체')
  expect(regionLabel('경기 수원시')).toBe('경기 수원시')
  expect(regionLabel(undefined)).toBe('')
})

it('길찾기 주소는 이름에 쉼표가 있어도 좌표와 섞이지 않는다', () => {
  expect(directionsTo({ name: '숲, 카페', lat: 37.5, lng: 127.1 })).toBe(
    'https://map.kakao.com/link/to/%EC%88%B2%2C%20%EC%B9%B4%ED%8E%98,37.5,127.1',
  )
})
