import type { InteriorLayout } from '../types'

export const LAYOUTS: Record<string, InteriorLayout> = {
  apt_2bed: {
    cols: 7,
    rows: 4,
    zones: [
      { id: '현관', name: '현관', x: 0, y: 3, w: 1, h: 1 },
      { id: '복도', name: '내부복도', x: 0, y: 1, w: 1, h: 2 },
      { id: '거실', name: '거실/식당', x: 1, y: 1, w: 3, h: 3 },
      { id: '주방', name: '주방', x: 4, y: 2, w: 3, h: 2 },
      { id: '침실1', name: '침실 1', x: 1, y: 0, w: 2, h: 1 },
      { id: '침실2', name: '침실 2', x: 3, y: 0, w: 2, h: 1 },
      { id: '화장실', name: '화장실', x: 5, y: 0, w: 2, h: 2 },
    ],
  },
  apt_1bed: {
    cols: 6,
    rows: 3,
    zones: [
      { id: '현관', name: '현관', x: 0, y: 2, w: 1, h: 1 },
      { id: '거실', name: '거실/식당', x: 1, y: 0, w: 3, h: 3 },
      { id: '침실', name: '침실', x: 4, y: 0, w: 2, h: 2 },
      { id: '주방', name: '주방', x: 0, y: 0, w: 1, h: 2 },
      { id: '화장실', name: '화장실', x: 4, y: 2, w: 2, h: 1 },
    ],
  },
  cafe: {
    cols: 8,
    rows: 4,
    zones: [
      { id: '홀', name: '홀/좌석', x: 0, y: 0, w: 5, h: 3 },
      { id: '카운터', name: '카운터', x: 0, y: 3, w: 5, h: 1 },
      { id: '주방', name: '주방', x: 5, y: 0, w: 3, h: 3 },
      { id: '창고', name: '창고', x: 5, y: 3, w: 3, h: 1 },
    ],
  },
  store: {
    cols: 6,
    rows: 4,
    zones: [
      { id: '매장', name: '매장', x: 0, y: 0, w: 4, h: 3 },
      { id: '계산대', name: '계산대', x: 0, y: 3, w: 4, h: 1 },
      { id: '창고', name: '창고', x: 4, y: 0, w: 2, h: 4 },
    ],
  },
  lobby: {
    cols: 8,
    rows: 3,
    zones: [
      { id: '로비', name: '로비', x: 0, y: 0, w: 5, h: 3 },
      { id: '경비실', name: '경비 데스크', x: 5, y: 0, w: 3, h: 2 },
      { id: '창고', name: '창고', x: 5, y: 2, w: 3, h: 1 },
    ],
  },
  utility: {
    cols: 3,
    rows: 2,
    zones: [{ id: '공간', name: '설비/기계', x: 0, y: 0, w: 3, h: 2 }],
  },
  rooftop: {
    cols: 5,
    rows: 3,
    zones: [{ id: '옥상', name: '옥상', x: 0, y: 0, w: 5, h: 3 }],
  },
  stair: {
    cols: 2,
    rows: 3,
    zones: [
      { id: '계단', name: '계단', x: 0, y: 0, w: 2, h: 2 },
      { id: '출입구', name: '출입구', x: 0, y: 2, w: 2, h: 1 },
    ],
  },
}
