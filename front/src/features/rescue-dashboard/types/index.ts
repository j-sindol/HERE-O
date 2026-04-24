export type Status = 'critical' | 'person' | 'fire' | 'clear' | 'unknown'

export type RoomLayoutType =
  | 'apt_2bed'
  | 'apt_1bed'
  | 'cafe'
  | 'store'
  | 'lobby'
  | 'utility'
  | 'rooftop'
  | 'stair'

export type LayoutZone = {
  id: string
  name: string
  x: number
  y: number
  w: number
  h: number
}

export type RoomLayout = {
  cols: number
  rows: number
  zones: LayoutZone[]
}

export type OccupantZone = {
  id: string
  cx: number
  cy: number
  r: number
  count: number
  confidence: number
  zoneName?: string
}

export type Building = {
  id: string
  name: string
  address: string
  reportedAt: string
  floors: Floor[]
}

export type Floor = {
  id: number
  label: string
  name: string
  status: Status
  summary: string
  signalCoverage: number
  stripRooms: StripRoom[]
  rooms: Room[]
}

export type StripRoom = {
  id: string
  label: string
  subLabel?: string
  status: Status
  width: number
  isStair?: boolean
}

export type Room = {
  id: string
  name: string
  status: Status
  occupants: number
  signal: number
  note?: string
  personProb?: number
  isCorridorOrStair?: boolean
  x: number
  y: number
  w: number
  h: number
  layoutType?: RoomLayoutType
  zones?: OccupantZone[]
}
