import type { IsoDateTime } from '@/types/api'

export type IncidentMode = 'FIRE' | 'RESCUE'

export type IncidentStatus = 'ACTIVE' | 'CLOSED'

export type LiveStatus = 'STABLE' | 'WEAK' | 'NONE' | 'UNKNOWN'

export type PersonPosition = {
  zoneId: string
  label: string
  x: number
  y: number
  confidence: number
}

export type AliveEspNode = {
  espNum: number
  x: number
  y: number
  lastSeenAt: IsoDateTime
}

export type LiveState = {
  personCount: number
  status: LiveStatus
  personPositions: PersonPosition[]
  aliveEspNodes: AliveEspNode[]
  tmp: number
  lastSignalAt: IsoDateTime
}

export type ActiveIncidentSummary = {
  incidentId: number
  mode: IncidentMode
  startedAt: IsoDateTime
  ignitionHomeId: string
}

export type Incident = {
  incidentId: number
  buildingId: number
  buildingName: string
  address: string
  mode: IncidentMode
  status: IncidentStatus
  startedAt: IsoDateTime
  endedAt?: IsoDateTime | null
  lastUpdatedAt: IsoDateTime
  ignitionHomeId: string
  activeHomeCount: number
  signalLoss: boolean
}

export type IncidentSnapshot = {
  snapshotAt: IsoDateTime
  homeId: string
  personCount: number
  status: LiveStatus
  tmp: number
  personPositions: PersonPosition[]
  aliveNodeEspNums: number[]
}

export type IncidentDetail = {
  incidentId: number
  buildingId: number
  mode: IncidentMode
  status: IncidentStatus
  startedAt: IsoDateTime
  lastUpdatedAt: IsoDateTime
  endedAt: IsoDateTime | null
  endedBy: string | null
  ignitionHomeId: string
  snapshots: IncidentSnapshot[]
}
