import type { IsoDateTime } from '@/types/api'
import type { EspNode, FireSensor, RpiNode } from '@/types/device'
import type { FloorPlanCategory, FloorPlanPolygonJson, FloorPlanRef } from '@/types/floorPlan'
import type { ActiveIncidentSummary, LiveState } from '@/types/incident'

export type Home = {
  homeId: string
  homeNumber: string
  homePlanRef: FloorPlanRef | null
  floorPlanZoneId: string | null
  rpi: RpiNode | null
  fireSensor: FireSensor | null
  espNodes: EspNode[]
  liveState: LiveState | null
}

export type Floor = {
  floorNumber: number
  floorPlanRef: FloorPlanRef | null
  homes: Home[]
}

export type FloorPlanRefMapEntry = {
  floorPlanId: number
  category: FloorPlanCategory
  typeCode: string
  polygonJson: FloorPlanPolygonJson
}

export type FloorPlanRefMap = Record<FloorPlanRef, FloorPlanRefMapEntry>

export type BuildingDetail = {
  buildingId: number
  name: string
  address: string
  buildingCode: string
  floorCount: number
  activeIncident: ActiveIncidentSummary | null
  floors: Floor[]
  floorPlans: FloorPlanRefMap
  homePlans: FloorPlanRefMap
}

export type Building = {
  buildingId: number
  name: string
  address: string
  buildingCode: string
  floorCount: number
  hasActiveIncident: boolean
}

export type BuildingFloorInput = {
  floorNumber: number
  homeCount: number
}

export type BuildingCreateRequest = {
  name: string
  address: string
  buildingCode: string
  floors: BuildingFloorInput[]
}

export type BuildingCreateResponse = {
  buildingId: number
  name: string
  address: string
  buildingCode: string
  floorCount: number
  totalHomeCount: number
  createdAt: IsoDateTime
}
