import normalSystemStatus from './fixtures/api/normalSystemStatus.json'
import normalModules from './fixtures/api/modules.normal.json'
import disasterModules from './fixtures/api/modules.disaster.json'
import disasterInitialStream from './fixtures/ws/disasterInitialStream.json'

type RoomVerdict = 'clear' | 'not_clear' | 'unknown'
type ModuleRole = 'corner' | 'thru' | 'ext' | 'special'
type MountSurface = 'ceiling' | 'ceilingDrop' | 'northWall' | 'southWall' | 'eastWall' | 'westWall' | 'entranceFrame'

type ModuleFixture = {
  module_id: string
  room_id: string
  label: string
  description: string
  role: ModuleRole
  mount_surface: MountSurface
  install_height_m: number
  svg_x: number
  svg_y: number
  scene_x: number
  scene_z: number
  alive: boolean
  rssi_dbm: number
  battery_pct: number | null
  packet_health: number
  residual_score: number
  fingerprint_distance: number
  last_seen_sec: number
}

type NormalStatusFixture = {
  rooms: Array<{
    room_id: string
    display_name: string
    state: 'clear' | 'occupied'
    confidence: number
    residual_score: number
    fingerprint_distance: number
    zones_populated_count: number
    info: string[]
  }>
}

type DisasterInitialFixture = {
  rooms: Array<{
    room_id: string
    display_name: string
    layer_d_verdict: RoomVerdict
    info: string[]
  }>
  occupants: Array<{
    id: number
    label: string
    x: number
    z: number
    likelihood: number
    status: string
    room: string
  }>
  events: Array<{
    time: string
    desc: string
    dotColor: string
    textColor: string
  }>
}

function mapModuleFixture(module: ModuleFixture) {
  return {
    id: module.module_id,
    room: module.room_id as 'A' | 'B' | 'C',
    name: module.label,
    description: module.description,
    role: module.role,
    mountSurface: module.mount_surface,
    height: module.install_height_m,
    svgX: module.svg_x,
    svgY: module.svg_y,
    sceneX: module.scene_x,
    sceneZ: module.scene_z,
    status: (module.alive ? 'alive' : 'dead') as 'alive' | 'dead',
    telemetry: {
      rssiDbm: module.rssi_dbm,
      batteryPct: module.battery_pct,
      packetHealth: module.packet_health,
      residualScore: module.residual_score,
      fingerprintDistance: module.fingerprint_distance,
      lastSeenSec: module.last_seen_sec,
    },
  }
}

function cloneTimeline(
  events: Array<{ time: string; desc: string; dotColor: string; textColor: string }>,
) {
  return events.map((event, index) => ({
    id: index + 1,
    time: event.time,
    desc: event.desc,
    dotColor: event.dotColor,
    textColor: event.textColor,
  }))
}

export function getNormalRoomsMock() {
  const fixture = normalSystemStatus as NormalStatusFixture

  return fixture.rooms.map((room) => ({
    id: room.room_id,
    name: room.display_name,
    verdict: (room.state === 'occupied' ? 'not_clear' : 'clear') as RoomVerdict,
    modules: { alive: 0, total: 0 },
    info: room.info.map((line) => `• ${line}`),
  }))
}

export function getDisasterRoomsMock() {
  const fixture = disasterInitialStream as DisasterInitialFixture

  return fixture.rooms.map((room) => ({
    id: room.room_id,
    name: room.display_name,
    verdict: room.layer_d_verdict as RoomVerdict,
    modules: { alive: 0, total: 0 },
    info: [...room.info],
  }))
}

export function getNormalOccupantsMock() {
  return []
}

export function getDisasterOccupantsMock() {
  const fixture = disasterInitialStream as DisasterInitialFixture
  return fixture.occupants.map((occupant) => ({ ...occupant }))
}

export function getNormalTimelineMock() {
  return []
}

export function getInitialDisasterTimelineMock() {
  const fixture = disasterInitialStream as DisasterInitialFixture
  return cloneTimeline(fixture.events)
}

export function getNormalSensorNodesMock() {
  return (normalModules as ModuleFixture[]).map(mapModuleFixture)
}

export function getDisasterSensorNodesMock() {
  return (disasterModules as ModuleFixture[]).map(mapModuleFixture)
}
