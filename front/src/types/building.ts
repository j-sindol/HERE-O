import type { IsoDateTime } from '@/types/api'
import type { EspNode, FireSensor, RpiNode } from '@/types/device'
import type {
  FloorPlanCategory,
  FloorPlanPolygonJson,
  FloorPlanRef,
  OcrStatus,
} from '@/types/floorPlan'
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
  ocrStatus: OcrStatus
  polygonJson: FloorPlanPolygonJson
  /** 도면 이미지 presigned GET URL. HOME 카테고리는 이 URL을 직접 렌더한다. */
  s3ImageUrl: string | null
  /** Sprint 7: FLOOR display_overlay PNG presigned URL (반투명 zone 시각화) */
  displayOverlayUrl: string | null
  /** Sprint 7: FLOOR zone_index PNG presigned URL (hover/click 판정 mask) */
  zoneIndexUrl: string | null
  /** Sprint 7: RGB/정수 ID → zoneId 매핑 */
  zoneIndexMap: Record<string, string> | null
}

export type FloorPlanRefMap = Record<FloorPlanRef, FloorPlanRefMapEntry>

export type BuildingDetail = {
  buildingId: number
  name: string
  address: string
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
  floors: BuildingFloorInput[]
}

export type BuildingCreateResponse = {
  buildingId: number
  name: string
  address: string
  floorCount: number
  totalHomeCount: number
  createdAt: IsoDateTime
}
