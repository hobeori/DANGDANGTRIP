import { areas, kinds } from '@/utils/trip'

/** 한눈에 고르는 분류. 여행지는 산책과 문화로 나누고 식당과 카페는 종류를 그대로 쓴다. */
export function category({ kind, tags = [] }) {
  if (kind !== 'attraction') return kinds[kind]
  return tags.includes('문화') && !tags.includes('산책') ? '문화' : '산책'
}

export const locationOf = ({ sido, sigungu }) => [sido, sigungu].filter(Boolean).join(' ')

/** 지도에 순서 번호와 구간 거리를 그릴 때 쓰는 값 */
export const markersOf = (items = []) =>
  items.map(({ place, order, leg_m }) => ({ ...place, order, leg_m }))

const UNKNOWN = ' 미확인'

/** 자료에 적힌 동반 구역. 구역을 확인해 달라는 안내가 따로 있으면 비워 둔다. */
export function areaText(place, check) {
  const known = place.area_note || areas[place.area]
  if (known) return known
  return check?.badges?.includes('구역' + UNKNOWN) ? '' : '구역' + UNKNOWN
}

/** 카카오맵의 길찾기 주소. 도착지를 채워 열고 출발지는 카카오맵에서 고른다. */
export const directionsTo = ({ name, lat, lng }) =>
  `https://map.kakao.com/link/to/${encodeURIComponent(name)},${lat},${lng}`
