import type { FloorPlanCategory, OcrStatus } from '@/types/floorPlan'
import type { IncidentMode, IncidentStatus, IncidentSnapshot } from '@/types/incident'
import type { BaselineStatus, BaselineTriggerReason } from '@/types/baseline'

// ---------------------------------------------------------------------------
// Shared dummy polygon data
// ---------------------------------------------------------------------------
export const DUMMY_POLYGON_HOME = {
  width: 10,
  height: 8,
  zones: [
    {
      id: 'living-room',
      label: '거실',
      points: [
        [0, 0],
        [6, 0],
        [6, 5],
        [0, 5],
      ],
    },
    {
      id: 'bedroom-1',
      label: '침실1',
      points: [
        [6, 0],
        [10, 0],
        [10, 4],
        [6, 4],
      ],
    },
    {
      id: 'bathroom',
      label: '욕실',
      points: [
        [6, 4],
        [10, 4],
        [10, 8],
        [6, 8],
      ],
    },
    {
      id: 'kitchen',
      label: '주방',
      points: [
        [0, 5],
        [6, 5],
        [6, 8],
        [0, 8],
      ],
    },
  ],
}

export const DUMMY_POLYGON_FLOOR = {
  width: 24,
  height: 12,
  zones: [
    {
      id: 'zone-1',
      label: '1호',
      points: [
        [0, 0],
        [6, 0],
        [6, 12],
        [0, 12],
      ],
    },
    {
      id: 'zone-2',
      label: '2호',
      points: [
        [6, 0],
        [12, 0],
        [12, 12],
        [6, 12],
      ],
    },
    {
      id: 'zone-3',
      label: '3호',
      points: [
        [12, 0],
        [18, 0],
        [18, 12],
        [12, 12],
      ],
    },
    {
      id: 'zone-4',
      label: '4호',
      points: [
        [18, 0],
        [24, 0],
        [24, 12],
        [18, 12],
      ],
    },
  ],
}

// ---------------------------------------------------------------------------
// DB entity types
// ---------------------------------------------------------------------------
export type DbEspNode = {
  espNum: number
  x: number
  y: number
  homeId: string
}

export type DbHome = {
  homeId: string
  buildingId: number
  floorNumber: number
  homeNumber: string
  homePlanId: number | null
  floorPlanZoneId: string | null
  rpiDeviceId: string | null
  fireSensorSerial: string | null
}

export type DbFloor = {
  floorNumber: number
  floorPlanId: number | null
}

export type DbBuilding = {
  buildingId: number
  name: string
  address: string
  floors: DbFloor[]
  activeIncidentId: number | null
  createdAt: string
}

export type DbFloorPlan = {
  floorPlanId: number
  buildingId: number
  category: FloorPlanCategory
  typeCode: string
  planRef: string
  ocrStatus: OcrStatus
  s3ImageUrl: string | null
  polygonJson: unknown
  /** Sprint 7: FLOOR pixel overlay 산출물. AI 미산출 단계에서는 null. */
  displayOverlayUrl: string | null
  zoneIndexUrl: string | null
  zoneIndexMap: Record<string, string> | null
  createdAt: string
  updatedAt: string
}

export type DbBaseline = {
  homeId: string
  baselineVersion: number
  calibratedAt: string
  nLinks: number
  nSubcarriers: number
  nModes: number
  varianceExplained: number
  status: BaselineStatus
  history: Array<{
    baselineVersion: number
    calibratedAt: string
    varianceExplained: number
    status: BaselineStatus
    triggerReason: BaselineTriggerReason
  }>
}

export type DbIncident = {
  incidentId: number
  buildingId: number
  mode: IncidentMode
  status: IncidentStatus
  startedAt: string
  endedAt: string | null
  lastUpdatedAt: string
  endedBy: string | null
  ignitionHomeId: string
  signalLoss: boolean
  snapshots: IncidentSnapshot[]
}

// ---------------------------------------------------------------------------
// In-memory collections
// ---------------------------------------------------------------------------
const buildings = new Map<number, DbBuilding>()
const homes = new Map<string, DbHome>()
const espNodes = new Map<string, DbEspNode>()
const floorPlans = new Map<number, DbFloorPlan>()
const incidents = new Map<number, DbIncident>()
const baselines = new Map<string, DbBaseline>()

let nextBuildingId = 1000
let nextFloorPlanId = 4000
let nextIncidentId = 7000

export const db = {
  buildings,
  homes,
  espNodes,
  floorPlans,
  incidents,
  baselines,
  genBuildingId: () => ++nextBuildingId,
  genFloorPlanId: () => ++nextFloorPlanId,
  genIncidentId: () => ++nextIncidentId,
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
export function now(): string {
  return new Date().toISOString()
}

export function homeIdsForBuilding(buildingId: number): string[] {
  return Array.from(homes.values())
    .filter((h) => h.buildingId === buildingId)
    .map((h) => h.homeId)
}

export function espNodesForHome(homeId: string): DbEspNode[] {
  return Array.from(espNodes.values()).filter((e) => e.homeId === homeId)
}

export function activeIncidentForBuilding(buildingId: number): DbIncident | undefined {
  return Array.from(incidents.values()).find(
    (i) => i.buildingId === buildingId && i.status === 'ACTIVE',
  )
}

/** Compose the BuildingDetail response shape from DB */
export function buildBuildingDetailResponse(buildingId: number) {
  const building = db.buildings.get(buildingId)
  if (!building) return null

  const activeIncident = building.activeIncidentId
    ? (db.incidents.get(building.activeIncidentId) ?? null)
    : null

  // 건물에 속한 모든 도면을 카테고리별로 분류 (매핑 여부 무관)
  const allBuildingPlans = Array.from(db.floorPlans.values()).filter(
    (p) => p.buildingId === buildingId,
  )
  const planMapEntry = (p: DbFloorPlan) => ({
    floorPlanId: p.floorPlanId,
    category: p.category,
    typeCode: p.typeCode,
    ocrStatus: p.ocrStatus,
    polygonJson: p.polygonJson,
    s3ImageUrl: p.s3ImageUrl,
    displayOverlayUrl: p.displayOverlayUrl,
    zoneIndexUrl: p.zoneIndexUrl,
    zoneIndexMap: p.zoneIndexMap,
  })
  const floorPlansMap: Record<string, object> = Object.fromEntries(
    allBuildingPlans.filter((p) => p.category === 'FLOOR').map((p) => [p.planRef, planMapEntry(p)]),
  )
  const homePlansMap: Record<string, object> = Object.fromEntries(
    allBuildingPlans.filter((p) => p.category === 'HOME').map((p) => [p.planRef, planMapEntry(p)]),
  )

  const floors = building.floors.map((f) => {
    const floorPlan = f.floorPlanId ? db.floorPlans.get(f.floorPlanId) : null
    const floorPlanRef = floorPlan?.planRef ?? null

    const floorHomes = Array.from(homes.values())
      .filter((h) => h.buildingId === buildingId && h.floorNumber === f.floorNumber)
      .map((h) => {
        const homePlan = h.homePlanId ? db.floorPlans.get(h.homePlanId) : null
        const homePlanRef = homePlan?.planRef ?? null

        return {
          homeId: h.homeId,
          homeNumber: h.homeNumber,
          homePlanRef,
          floorPlanZoneId: h.floorPlanZoneId,
          rpi: h.rpiDeviceId ? { rpiDeviceId: h.rpiDeviceId } : null,
          fireSensor: h.fireSensorSerial ? { serialNumber: h.fireSensorSerial } : null,
          espNodes: espNodesForHome(h.homeId).map(({ espNum, x, y }) => ({ espNum, x, y })),
          liveState: null,
        }
      })

    return {
      floorNumber: f.floorNumber,
      floorPlanRef,
      homes: floorHomes,
    }
  })

  return {
    buildingId: building.buildingId,
    name: building.name,
    address: building.address,
    floorCount: building.floors.length,
    activeIncident: activeIncident
      ? {
          incidentId: activeIncident.incidentId,
          mode: activeIncident.mode,
          startedAt: activeIncident.startedAt,
          ignitionHomeId: activeIncident.ignitionHomeId,
        }
      : null,
    floors,
    floorPlans: floorPlansMap,
    homePlans: homePlansMap,
  }
}
