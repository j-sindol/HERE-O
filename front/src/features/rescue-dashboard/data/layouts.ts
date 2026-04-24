import type { RoomLayout } from '../types'

export const ROOM_LAYOUTS: Record<string, RoomLayout> = {
  apt_2bed: {
    cols: 7,
    rows: 4,
    zones: [
      { id: '현관', name: '현관', x: 0, y: 3, w: 1, h: 1 },
      { id: '내부복도', name: '내부복도', x: 0, y: 1, w: 1, h: 2 },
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

export const ZONE_COLORS: Record<string, { fill: string; stroke: string; text: string }> = {
  거실: { fill: 'rgba(60,100,200,0.12)', stroke: 'rgba(60,120,220,0.45)', text: '#7AA4E0' },
  홀: { fill: 'rgba(60,100,200,0.12)', stroke: 'rgba(60,120,220,0.45)', text: '#7AA4E0' },
  로비: { fill: 'rgba(60,100,200,0.12)', stroke: 'rgba(60,120,220,0.45)', text: '#7AA4E0' },
  매장: { fill: 'rgba(60,100,200,0.12)', stroke: 'rgba(60,120,220,0.45)', text: '#7AA4E0' },
  침실: { fill: 'rgba(100,60,180,0.12)', stroke: 'rgba(110,70,200,0.45)', text: '#A080D0' },
  '침실 1': { fill: 'rgba(100,60,180,0.12)', stroke: 'rgba(110,70,200,0.45)', text: '#A080D0' },
  '침실 2': { fill: 'rgba(100,60,180,0.12)', stroke: 'rgba(110,70,200,0.45)', text: '#A080D0' },
  주방: { fill: 'rgba(60,160,100,0.12)', stroke: 'rgba(60,170,100,0.45)', text: '#6AC890' },
  카운터: { fill: 'rgba(40,120,80,0.10)', stroke: 'rgba(50,140,90,0.38)', text: '#50A870' },
  계산대: { fill: 'rgba(40,120,80,0.10)', stroke: 'rgba(50,140,90,0.38)', text: '#50A870' },
  화장실: { fill: 'rgba(40,120,180,0.12)', stroke: 'rgba(50,130,190,0.45)', text: '#5090C0' },
  현관: { fill: 'rgba(80,80,80,0.14)', stroke: 'rgba(100,100,100,0.38)', text: '#7A8A9A' },
  내부복도: { fill: 'rgba(30,50,70,0.14)', stroke: 'rgba(40,70,100,0.38)', text: '#5A7A9A' },
  창고: { fill: 'rgba(60,60,60,0.14)', stroke: 'rgba(80,80,80,0.38)', text: '#6A7A8A' },
  경비실: { fill: 'rgba(80,80,80,0.14)', stroke: 'rgba(100,100,100,0.38)', text: '#7A8A9A' },
  '경비 데스크': { fill: 'rgba(80,80,80,0.14)', stroke: 'rgba(100,100,100,0.38)', text: '#7A8A9A' },
  계단: { fill: 'rgba(30,50,70,0.18)', stroke: 'rgba(40,70,100,0.38)', text: '#5A7A9A' },
  출입구: { fill: 'rgba(30,80,60,0.12)', stroke: 'rgba(40,100,70,0.38)', text: '#50907A' },
  '설비/기계': { fill: 'rgba(50,50,50,0.18)', stroke: 'rgba(70,70,70,0.38)', text: '#708090' },
  옥상: { fill: 'rgba(20,60,40,0.14)', stroke: 'rgba(30,80,50,0.38)', text: '#408060' },
}

export const DEFAULT_ZONE_COLOR = {
  fill: 'rgba(50,70,100,0.12)',
  stroke: 'rgba(60,90,130,0.38)',
  text: '#6A8AAA',
}
