import type { IsoDateTime } from '@/types/api'
import type { Incident, IncidentMode, LiveState } from '@/types/incident'
import type { OcrStatus } from '@/types/floorPlan'

export type WsEnvelope<TType extends string, TData> = {
  type: TType
  timestamp: IsoDateTime
  data: TData
}

export type FireBuildingsSnapshotData = {
  items: Incident[]
}

export type FireBuildingsSnapshot = WsEnvelope<'FIRE_BUILDINGS_SNAPSHOT', FireBuildingsSnapshotData>

export type BuildingLiveHome = {
  homeId: string
  liveState: LiveState | null
}

export type BuildingLiveSnapshotData = {
  buildingId: number
  incidentId: number
  mode: IncidentMode
  homes: BuildingLiveHome[]
}

export type BuildingLiveSnapshot = WsEnvelope<'BUILDING_LIVE_SNAPSHOT', BuildingLiveSnapshotData>

export type FloorPlanOcrUpdatedData = {
  floorPlanId: number
  buildingId: number
  ocrStatus: OcrStatus
  mongoDocId: string | null
  errorCode: string | null
  errorMessage: string | null
}

export type FloorPlanOcrUpdated = WsEnvelope<'FLOOR_PLAN_OCR_UPDATED', FloorPlanOcrUpdatedData>
