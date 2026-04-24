export type RoomStatus = 'critical' | 'person' | 'fire' | 'clear' | 'unknown'
export type FireRisk = 'NONE' | 'LOW' | 'MEDIUM' | 'HIGH'
export type RoomType = 'room' | 'corridor' | 'stair'

export type OccupantZone = {
  id: string
  name: string
  cx: number
  cy: number
  r: number
  conf: number
  count: number
}

export type Room = {
  id: string
  label: string
  name: string
  type: RoomType
  status: RoomStatus
  priority?: number | null
  personProb?: number
  personCount?: number
  fireRisk?: FireRisk
  signal: number
  note?: string
  /** position & size in the floor-plan SVG (viewBox 800x460) */
  x: number
  y: number
  w: number
  h: number
  /** weight for building-overview row layout */
  rowW: number
  /** interior layout key (for RoomInterior drill-down) */
  layout?: string
  occupants?: number
  zones?: OccupantZone[]
}

export type TeamMarker = {
  id: string
  label: string
  x: number
  y: number
}

export type Floor = {
  id: number
  label: string
  name: string
  rooms: Room[]
  teams: TeamMarker[]
  signalLost: string[]
}

export type InteriorZone = {
  id: string
  name: string
  x: number
  y: number
  w: number
  h: number
}

export type InteriorLayout = {
  cols: number
  rows: number
  zones: InteriorZone[]
}

export type TickerItem = {
  id: number
  msg: string
  tag: 'ALERT' | 'WARNING' | 'INFO' | 'UPDATE'
}
