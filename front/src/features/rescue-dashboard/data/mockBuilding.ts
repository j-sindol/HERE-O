import type { Building, Floor, OccupantZone, Room, RoomLayoutType, StripRoom } from '../types'

// ─── SVG floor plan coordinate constants ─────────────────────────────────────
const FP_X0 = 18
const FP_Y0 = 130
const FP_W = 688
const FP_H = 300

// ─── Apartment layout constants ───────────────────────────────────────────────
const STAIR_W = 74 // pixels for stairwell column
const APT_H = 220 // apartment room height
const COR_H = 80 // corridor height (APT_H + COR_H = FP_H = 300)

type RoomExtras = Partial<
  Pick<Room, 'occupants' | 'signal' | 'personProb' | 'note'> & {
    layoutType: RoomLayoutType
    zones: OccupantZone[]
  }
>

// Converts a strip definition into SVG-positioned rooms (all same height)
// Used for commercial / utility floors (1F, 2F, 5F)
function makeFloorRooms(
  strip: StripRoom[],
  extras: Partial<Record<string, RoomExtras>> = {},
): Room[] {
  const totalW = strip.reduce((s, r) => s + r.width, 0)
  const scale = FP_W / totalW
  let cx = FP_X0
  const rooms: Room[] = []

  for (let i = 0; i < strip.length; i++) {
    const sr = strip[i]
    const w = i === strip.length - 1 ? FP_X0 + FP_W - cx : Math.round(sr.width * scale)
    const ex = extras[sr.id] ?? {}
    const defSignal =
      sr.status === 'unknown' || sr.status === 'fire' ? 0 : sr.status === 'critical' ? 35 : 80
    rooms.push({
      id: sr.id,
      name: sr.label,
      status: sr.status,
      occupants: ex.occupants ?? 0,
      signal: ex.signal ?? defSignal,
      personProb: ex.personProb,
      note: ex.note,
      layoutType: sr.isStair ? 'stair' : ex.layoutType,
      zones: ex.zones,
      isCorridorOrStair: sr.isStair ?? false,
      x: cx,
      y: FP_Y0,
      w,
      h: FP_H,
    })
    cx += w
  }
  return rooms
}

// Converts a strip into an apartment-style floor plan with corridor
// Used for residential floors (3F, 4F):
//   stairA | [apts row] | stairB
//                [corridor]
function makeAptRooms(
  strip: StripRoom[],
  extras: Partial<Record<string, RoomExtras>> = {},
): Room[] {
  const stairA = strip[0]
  const stairB = strip[strip.length - 1]
  const midStrip = strip.slice(1, -1)

  const midTotalW = midStrip.reduce((s, r) => s + r.width, 0)
  const availW = FP_W - STAIR_W * 2 // 540
  const midScale = availW / midTotalW

  const rooms: Room[] = []
  const floorPrefix = stairA.id.split('-')[0] // e.g. '4' from '4-SA'

  // Stair A
  rooms.push({
    id: stairA.id,
    name: stairA.label,
    status: stairA.status,
    occupants: 0,
    signal: extras[stairA.id]?.signal ?? 80,
    isCorridorOrStair: true,
    layoutType: 'stair',
    x: FP_X0,
    y: FP_Y0,
    w: STAIR_W,
    h: FP_H,
  })

  // Apartment rooms
  let cx = FP_X0 + STAIR_W
  for (let i = 0; i < midStrip.length; i++) {
    const sr = midStrip[i]
    const w =
      i === midStrip.length - 1 ? FP_X0 + FP_W - STAIR_W - cx : Math.round(sr.width * midScale)
    const ex = extras[sr.id] ?? {}
    const defSignal =
      sr.status === 'unknown' || sr.status === 'fire' ? 0 : sr.status === 'critical' ? 35 : 80
    rooms.push({
      id: sr.id,
      name: sr.label,
      status: sr.status,
      occupants: ex.occupants ?? 0,
      signal: ex.signal ?? defSignal,
      personProb: ex.personProb,
      note: ex.note,
      layoutType: ex.layoutType ?? 'apt_2bed',
      zones: ex.zones,
      isCorridorOrStair: false,
      x: cx,
      y: FP_Y0,
      w,
      h: APT_H,
    })
    cx += w
  }

  // Corridor (spans full width between stairs)
  rooms.push({
    id: `${floorPrefix}-COR`,
    name: '복도',
    status: 'clear',
    occupants: 0,
    signal: 75,
    isCorridorOrStair: true,
    x: FP_X0 + STAIR_W,
    y: FP_Y0 + APT_H,
    w: availW,
    h: COR_H,
  })

  // Stair B
  rooms.push({
    id: stairB.id,
    name: stairB.label,
    status: stairB.status,
    occupants: 0,
    signal: extras[stairB.id]?.signal ?? 80,
    isCorridorOrStair: true,
    layoutType: 'stair',
    x: FP_X0 + FP_W - STAIR_W,
    y: FP_Y0,
    w: STAIR_W,
    h: FP_H,
  })

  return rooms
}

// ─── Strip definitions (source of truth for room set per floor) ───────────────

const strip5F: StripRoom[] = [
  { id: '5-SA', label: 'ST-A', status: 'unknown', width: 60, isStair: true },
  { id: '5-기계실', label: '기계실', status: 'unknown', width: 130 },
  { id: '5-옥상', label: '옥상', status: 'clear', width: 306 },
  { id: '5-SB', label: 'ST-B', status: 'unknown', width: 60, isStair: true },
]

const strip4F: StripRoom[] = [
  { id: '4-SA', label: 'ST-A', status: 'clear', width: 60, isStair: true },
  { id: '401', label: '401호', subLabel: '● 2명', status: 'person', width: 157 },
  { id: '402', label: '402호', status: 'clear', width: 157 },
  { id: '403', label: '403호', subLabel: '● 1명', status: 'person', width: 122 },
  { id: '4-SB', label: 'ST-B', status: 'clear', width: 60, isStair: true },
]

const strip3F: StripRoom[] = [
  { id: '3-SA', label: 'ST-A', status: 'unknown', width: 60, isStair: true },
  { id: '301', label: '301호', subLabel: '🔥 화재', status: 'fire', width: 157 },
  { id: '302', label: '302호', subLabel: '위험', status: 'critical', width: 157 },
  { id: '303', label: '303호', status: 'unknown', width: 122 },
  { id: '3-SB', label: 'ST-B', status: 'clear', width: 60, isStair: true },
]

const strip2F: StripRoom[] = [
  { id: '2-SA', label: 'ST-A', status: 'clear', width: 60, isStair: true },
  { id: '카페', label: '카페', subLabel: '🔥', status: 'fire', width: 220 },
  { id: '편의점', label: '편의점', subLabel: '🔥', status: 'fire', width: 140 },
  { id: '2-화장실', label: '화장실', status: 'clear', width: 76 },
  { id: '2-SB', label: 'ST-B', status: 'clear', width: 60, isStair: true },
]

const strip1F: StripRoom[] = [
  { id: '1-SA', label: 'ST-A', status: 'clear', width: 60, isStair: true },
  { id: '로비', label: '로비', status: 'clear', width: 250 },
  { id: '경비실', label: '경비실', status: 'clear', width: 75 },
  { id: '창고', label: '창고', status: 'clear', width: 111 },
  { id: '1-SB', label: 'ST-B', status: 'clear', width: 60, isStair: true },
]

// ─── Floor rooms ──────────────────────────────────────────────────────────────

const floor5Rooms = makeFloorRooms(strip5F, {
  '5-기계실': { signal: 0, note: '신호 손실', layoutType: 'utility' },
  '5-옥상': { signal: 65, note: '접근 가능', layoutType: 'rooftop' },
})

const floor4Rooms = makeAptRooms(strip4F, {
  '401': {
    occupants: 2,
    signal: 72,
    personProb: 0.75,
    note: '거실 방향 2명 감지',
    layoutType: 'apt_2bed',
    zones: [{ id: 'z1', cx: 0.3, cy: 0.55, r: 0.18, count: 2, confidence: 0.87, zoneName: '거실' }],
  },
  '402': { signal: 91, layoutType: 'apt_2bed' },
  '403': {
    occupants: 1,
    signal: 58,
    personProb: 0.55,
    note: '침실 방향 1명 추정 · 신호 불안정',
    layoutType: 'apt_1bed',
    zones: [{ id: 'z2', cx: 0.6, cy: 0.35, r: 0.15, count: 1, confidence: 0.73, zoneName: '침실' }],
  },
})

const floor3Rooms = makeAptRooms(strip3F, {
  '301': { signal: 0, note: '화재 진행 중 · 진입 금지', layoutType: 'apt_2bed' },
  '302': {
    occupants: 1,
    signal: 35,
    personProb: 0.72,
    note: '1명 추정 · 즉시 진입 요망',
    layoutType: 'apt_1bed',
    zones: [{ id: 'z3', cx: 0.4, cy: 0.5, r: 0.16, count: 1, confidence: 0.61, zoneName: '거실' }],
  },
  '303': { signal: 0, note: '신호 손실', layoutType: 'apt_1bed' },
})

const floor2Rooms = makeFloorRooms(strip2F, {
  카페: { signal: 0, note: '화재 진행 중', layoutType: 'cafe' },
  편의점: { signal: 0, note: '화재 확산 중', layoutType: 'store' },
  '2-화장실': { signal: 88, layoutType: 'utility' },
})

const floor1Rooms = makeFloorRooms(strip1F, {
  로비: { signal: 90, layoutType: 'lobby' },
  경비실: { signal: 82, layoutType: 'utility' },
  창고: { signal: 85, layoutType: 'utility' },
})

// ─── Alert messages ───────────────────────────────────────────────────────────

export const BUILDING_ALERTS = [
  '[3F-301호] 화재 진행 중 — 진입 금지',
  '[4F-401호] 요구조자 2명 감지',
  '[2F] 카페·편의점 화재 확산 중',
]

export const FLOOR_ALERTS: Record<number, string[]> = {
  1: ['[1F] 모든 구역 신호 정상 · 이상 없음'],
  2: ['[2F-카페] 화재 진행 중 — 대피 유도', '[2F-편의점] 화재 확산 중 — 진입 금지'],
  3: ['[3F-301호] 화재 진행 중 — 진입 금지', '[3F-302호] 요구조자 1명 추정 · 즉시 진입'],
  4: ['[4F-401호] 요구조자 2명 감지', '[4F-403호] 1명 추정 · 신호 불안정'],
  5: ['[5F] 설비층 전역 신호 손실 · 접근 주의'],
}

// ─── Building ─────────────────────────────────────────────────────────────────

const floors: Floor[] = [
  {
    id: 5,
    label: '5F',
    name: '옥상/설비층',
    status: 'unknown',
    summary: '설비층 · 신호 손실 구역',
    signalCoverage: 12,
    stripRooms: strip5F,
    rooms: floor5Rooms,
  },
  {
    id: 4,
    label: '4F',
    name: '주거층',
    status: 'person',
    summary: '주거층 · 401호 2명, 403호 1명 감지',
    signalCoverage: 72,
    stripRooms: strip4F,
    rooms: floor4Rooms,
  },
  {
    id: 3,
    label: '3F',
    name: '주거층',
    status: 'fire',
    summary: '주거층 · 301호 화재 진행, 302호 위험',
    signalCoverage: 31,
    stripRooms: strip3F,
    rooms: floor3Rooms,
  },
  {
    id: 2,
    label: '2F',
    name: '상업층',
    status: 'critical',
    summary: '상업층 · 카페·편의점 화재 확산 중',
    signalCoverage: 8,
    stripRooms: strip2F,
    rooms: floor2Rooms,
  },
  {
    id: 1,
    label: '1F',
    name: '로비층',
    status: 'clear',
    summary: '로비층 · 전 구역 이상 없음',
    signalCoverage: 88,
    stripRooms: strip1F,
    rooms: floor1Rooms,
  },
]

export const BUILDING: Building = {
  id: 'BLD-047',
  name: '한강변 주상복합 A동',
  address: 'BLD-047',
  reportedAt: '14:24:11',
  floors,
}
