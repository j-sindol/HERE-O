import type { IsoDateTime } from '@/types/api'
import type { Incident, IncidentMode, LiveState } from '@/types/incident'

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
