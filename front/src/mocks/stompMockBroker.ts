import { mockPublish, mockRegistry } from '@/mocks/mockTransport'
import { db, espNodesForHome, homeIdsForBuilding } from '@/mocks/db'

let intervalId: ReturnType<typeof setInterval> | null = null

function jitter(v: number): number {
  return Math.round((v + (Math.random() - 0.5) * 0.4) * 10) / 10
}

function envelope(type: string, data: unknown): string {
  return JSON.stringify({ type, timestamp: new Date().toISOString(), data })
}

function buildFireBuildingsSnapshot() {
  const items = Array.from(db.incidents.values())
    .filter((i) => i.status === 'ACTIVE')
    .map((i) => {
      const building = db.buildings.get(i.buildingId)
      return {
        incidentId: i.incidentId,
        buildingId: i.buildingId,
        buildingName: building?.name ?? '',
        address: building?.address ?? '',
        mode: i.mode,
        status: i.status,
        startedAt: i.startedAt,
        lastUpdatedAt: new Date().toISOString(),
        ignitionHomeId: i.ignitionHomeId,
        activeHomeCount: homeIdsForBuilding(i.buildingId).length,
        signalLoss: false,
      }
    })
  return { items }
}

function buildBuildingLiveSnapshot(buildingId: number, incidentId: number) {
  const incident = db.incidents.get(incidentId)
  if (!incident || incident.status !== 'ACTIVE') return null

  const homeIds = homeIdsForBuilding(buildingId)
  const ts = new Date().toISOString()

  const homes = homeIds.map((homeId) => {
    const isTarget = incident.mode === 'FIRE' || homeId === incident.ignitionHomeId
    if (!isTarget) return { homeId, liveState: null }

    const esps = espNodesForHome(homeId)
    if (esps.length === 0) return { homeId, liveState: null }

    // Drift person around first esp node position (좌표는 정규화 0~1)
    const base = esps[0]
    const clamp01 = (v: number) => Math.min(1, Math.max(0, v))
    return {
      homeId,
      liveState: {
        personCount: 1,
        status: 'STABLE',
        personPositions: [
          {
            zoneId: 'living-room',
            label: '거실',
            x: clamp01(jitter(base.x + 0.1)),
            y: clamp01(jitter(base.y + 0.15)),
            confidence: Math.round((0.75 + Math.random() * 0.2) * 100) / 100,
          },
        ],
        aliveEspNodes: esps.map((e) => ({
          espNum: e.espNum,
          x: e.x,
          y: e.y,
          lastSeenAt: ts,
        })),
        lastSignalAt: ts,
      },
    }
  })

  return { buildingId, incidentId, mode: incident.mode, homes }
}

function tick() {
  if (mockRegistry.has('/topic/fire-buildings')) {
    mockPublish(
      '/topic/fire-buildings',
      envelope('FIRE_BUILDINGS_SNAPSHOT', buildFireBuildingsSnapshot()),
    )
  }

  for (const topic of mockRegistry.keys()) {
    const m = topic.match(/^\/topic\/buildings\/(\d+)\/live$/)
    if (!m) continue
    const buildingId = Number(m[1])
    const building = db.buildings.get(buildingId)
    if (!building?.activeIncidentId) continue
    const snap = buildBuildingLiveSnapshot(buildingId, building.activeIncidentId)
    if (snap) mockPublish(topic, envelope('BUILDING_LIVE_SNAPSHOT', snap))
  }
}

export function startMockBroker(): void {
  if (intervalId) clearInterval(intervalId)
  intervalId = setInterval(tick, 500)
}

export function stopMockBroker(): void {
  if (intervalId) {
    clearInterval(intervalId)
    intervalId = null
  }
}
