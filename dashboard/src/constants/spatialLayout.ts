export type RoomKey = 'A' | 'B' | 'C'
export type ModuleRole = 'corner' | 'thru' | 'ext' | 'special'
export type MountSurface = 'ceiling' | 'ceilingDrop' | 'northWall' | 'southWall' | 'eastWall' | 'westWall' | 'entranceFrame'

export interface RoomSvgBounds {
  left: number
  top: number
  right: number
  bottom: number
}

export interface RoomSceneConfig {
  x: number
  z: number
  w: number
  d: number
  name: string
  sizeLabel: string
  areaLabel: string
}

export interface ModulePlacement {
  id: string
  room: RoomKey
  name: string
  description: string
  svgX: number
  svgY: number
  sceneX: number
  sceneZ: number
  height: number
  role: ModuleRole
  mountSurface: MountSurface
}

export interface DoorPlacement {
  id: string
  axis: 'yz' | 'xz'
  x: number
  z: number
  width: number
  height: number
  swing: 1 | -1
}

export const ROOM_SVG_BOUNDS: Record<RoomKey, RoomSvgBounds> = {
  A: { left: 70, top: 70, right: 370, bottom: 440 },
  B: { left: 390, top: 70, right: 730, bottom: 240 },
  C: { left: 390, top: 260, right: 730, bottom: 440 },
}

export const ROOM_SCENE: Record<RoomKey, RoomSceneConfig> = {
  A: { x: -3.2, z: -0.5, w: 5.6, d: 7.0, name: '거실', sizeLabel: '5.6 × 7.0m', areaLabel: '39.2㎡' },
  B: { x: 2.8, z: -2.1, w: 6.4, d: 3.2, name: '안방', sizeLabel: '6.4 × 3.2m', areaLabel: '20.5㎡' },
  C: { x: 2.8, z: 1.5, w: 6.4, d: 3.4, name: '부엌', sizeLabel: '6.4 × 3.4m', areaLabel: '21.8㎡' },
}

export const MODULE_ROLE_COLOR: Record<ModuleRole, string> = {
  corner: 'var(--cyan)',
  thru: '#f59e0b',
  ext: '#93c5fd',
  special: '#a78bfa',
}

export const MODULE_ROLE_LABEL: Record<ModuleRole, string> = {
  corner: '코너 커버',
  thru: '공유벽 연계',
  ext: '외벽 baseline',
  special: '특수 보정',
}

export const MOUNT_SURFACE_LABEL: Record<MountSurface, string> = {
  ceiling: '천장 부착',
  ceilingDrop: '천장 드롭 브래킷',
  northWall: '북측 벽 부착',
  southWall: '남측 벽 부착',
  eastWall: '동측 벽 부착',
  westWall: '서측 벽 부착',
  entranceFrame: '현관 프레임 부착',
}

export const MODULE_PLACEMENTS: ModulePlacement[] = [
  { id: 'A1', room: 'A', name: 'A1 · 거실 북서 코너', description: '거실 북서 코너 상부 벽면 커버', svgX: 110, svgY: 110, sceneX: -5.78, sceneZ: -3.86, height: 2.4, role: 'corner', mountSurface: 'westWall' },
  { id: 'A2', room: 'A', name: 'A2 · 거실 북동 코너', description: 'A-B 문 상단 북동 코너 커버', svgX: 355, svgY: 110, sceneX: -0.52, sceneZ: -3.5, height: 2.4, role: 'corner', mountSurface: 'eastWall' },
  { id: 'A3', room: 'A', name: 'A3 · 거실 남동 코너', description: 'A-C 문 상단 남동 코너 커버', svgX: 355, svgY: 415, sceneX: -0.52, sceneZ: 2.56, height: 2.4, role: 'corner', mountSurface: 'eastWall' },
  { id: 'A4', room: 'A', name: 'A4 · 거실 남서 코너', description: '현관 방향 남서 코너 벽면', svgX: 110, svgY: 415, sceneX: -5.78, sceneZ: 2.72, height: 2.4, role: 'corner', mountSurface: 'westWall' },
  { id: 'A5', room: 'A', name: 'A5 · 거실 공유벽 중앙', description: '동쪽 공유벽 중앙 through-wall 포인트', svgX: 355, svgY: 260, sceneX: -0.42, sceneZ: -0.48, height: 2.0, role: 'thru', mountSurface: 'eastWall' },
  { id: 'A6', room: 'A', name: 'A6 · 거실 북측 외벽', description: '창문 방향 북측 외벽 baseline', svgX: 220, svgY: 95, sceneX: -3.2, sceneZ: -3.88, height: 1.8, role: 'ext', mountSurface: 'northWall' },
  { id: 'A7', room: 'A', name: 'A7 · 현관 진입 감지', description: '현관 안쪽 출입 프레임 전용 감지', svgX: 90, svgY: 380, sceneX: -5.96, sceneZ: 1.8, height: 2.0, role: 'special', mountSurface: 'entranceFrame' },
  { id: 'A8', room: 'A', name: 'A8 · 거실 중앙 보정', description: '넓은 거실 중앙 dead zone 천장 보정', svgX: 220, svgY: 255, sceneX: -3.2, sceneZ: -0.48, height: 2.45, role: 'special', mountSurface: 'ceiling' },
  { id: 'B1', room: 'B', name: 'B1 · 안방 북서 코너', description: '안방 북서 코너 벽면 커버', svgX: 410, svgY: 90, sceneX: -0.28, sceneZ: -3.56, height: 2.4, role: 'corner', mountSurface: 'westWall' },
  { id: 'B2', room: 'B', name: 'B2 · 안방 북동 코너', description: '안방 북동 코너 벽면 커버', svgX: 710, svgY: 90, sceneX: 5.88, sceneZ: -3.56, height: 2.4, role: 'corner', mountSurface: 'eastWall' },
  { id: 'B3', room: 'B', name: 'B3 · 안방 남동 코너', description: '안방 남동 코너 벽면 커버', svgX: 710, svgY: 225, sceneX: 5.88, sceneZ: -0.66, height: 2.4, role: 'corner', mountSurface: 'eastWall' },
  { id: 'B4', room: 'B', name: 'B4 · 안방 남서 코너', description: '안방 남서 코너 벽면 커버', svgX: 410, svgY: 225, sceneX: -0.28, sceneZ: -0.66, height: 2.4, role: 'corner', mountSurface: 'westWall' },
  { id: 'B5', room: 'B', name: 'B5 · 안방 서측 공유벽', description: '거실과 맞닿는 서측 공유벽 중앙', svgX: 410, svgY: 155, sceneX: -0.3, sceneZ: -2.1, height: 2.0, role: 'thru', mountSurface: 'westWall' },
  { id: 'B6', room: 'B', name: 'B6 · 안방 남측 공유벽', description: '부엌과 맞닿는 남측 공유벽 중앙', svgX: 560, svgY: 225, sceneX: 2.8, sceneZ: -0.64, height: 2.0, role: 'thru', mountSurface: 'southWall' },
  { id: 'B7', room: 'B', name: 'B7 · 안방 북측 외벽', description: '안방 북측 창문 baseline', svgX: 560, svgY: 85, sceneX: 2.8, sceneZ: -3.58, height: 1.8, role: 'ext', mountSurface: 'northWall' },
  { id: 'B8', room: 'B', name: 'B8 · 안방 중앙 저고도', description: '높이 다양성 확보용 중앙 드롭 브래킷', svgX: 560, svgY: 155, sceneX: 2.8, sceneZ: -2.08, height: 1.5, role: 'special', mountSurface: 'ceilingDrop' },
  { id: 'C1', room: 'C', name: 'C1 · 부엌 북서 코너', description: '부엌 북서 코너 벽면 커버', svgX: 410, svgY: 280, sceneX: -0.28, sceneZ: -0.06, height: 2.4, role: 'corner', mountSurface: 'westWall' },
  { id: 'C2', room: 'C', name: 'C2 · 부엌 북동 코너', description: '부엌 북동 코너 벽면 커버', svgX: 710, svgY: 280, sceneX: 5.88, sceneZ: -0.06, height: 2.4, role: 'corner', mountSurface: 'eastWall' },
  { id: 'C3', room: 'C', name: 'C3 · 부엌 남동 코너', description: '부엌 남동 코너 벽면 커버', svgX: 710, svgY: 425, sceneX: 5.88, sceneZ: 3.04, height: 2.4, role: 'corner', mountSurface: 'eastWall' },
  { id: 'C4', room: 'C', name: 'C4 · 부엌 남서 코너', description: '부엌 남서 코너 벽면 커버', svgX: 410, svgY: 425, sceneX: -0.28, sceneZ: 3.04, height: 2.4, role: 'corner', mountSurface: 'westWall' },
  { id: 'C5', room: 'C', name: 'C5 · 부엌 북측 공유벽', description: '안방과 맞닿는 북측 공유벽 중앙', svgX: 560, svgY: 280, sceneX: 2.8, sceneZ: -0.06, height: 2.0, role: 'thru', mountSurface: 'northWall' },
  { id: 'C6', room: 'C', name: 'C6 · 부엌 서측 공유벽', description: '거실과 맞닿는 서측 공유벽 중앙', svgX: 410, svgY: 350, sceneX: -0.3, sceneZ: 1.5, height: 2.0, role: 'thru', mountSurface: 'westWall' },
  { id: 'C7', room: 'C', name: 'C7 · 부엌 동측 외벽', description: '부엌 외벽 baseline 포인트', svgX: 710, svgY: 350, sceneX: 5.9, sceneZ: 1.5, height: 1.8, role: 'ext', mountSurface: 'eastWall' },
  { id: 'C8', room: 'C', name: 'C8 · 부엌 간섭 보정', description: '냉장고·싱크대 반대편 특수 보정', svgX: 560, svgY: 380, sceneX: 2.95, sceneZ: 2.5, height: 2.0, role: 'special', mountSurface: 'southWall' },
]

export const INTERIOR_DOORS: DoorPlacement[] = [
  { id: 'A-B', axis: 'yz', x: -0.4, z: -1.99, width: 0.9, height: 2.1, swing: 1 },
  { id: 'A-C', axis: 'yz', x: -0.4, z: 2.18, width: 0.9, height: 2.1, swing: -1 },
  { id: 'B-C', axis: 'xz', x: 2.24, z: -0.35, width: 0.9, height: 2.1, swing: 1 },
]

export function moduleToScenePosition(module: ModulePlacement) {
  return {
    x: module.sceneX,
    y: module.height,
    z: module.sceneZ,
  }
}
