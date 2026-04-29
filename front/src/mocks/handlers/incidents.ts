import { http, HttpResponse } from 'msw'
import { db, now, activeIncidentForBuilding, homeIdsForBuilding } from '@/mocks/db'
import type { IncidentMode, IncidentStatus } from '@/types/incident'

export const incidentHandlers = [
  // GET /incidents
  http.get('*/api/v1/incidents', ({ request }) => {
    const url = new URL(request.url)
    const status = url.searchParams.get('status') as IncidentStatus | null
    const buildingId = url.searchParams.get('buildingId')
      ? Number(url.searchParams.get('buildingId'))
      : null
    const mode = url.searchParams.get('mode') as IncidentMode | null
    const page = Number(url.searchParams.get('page') ?? 0)
    const size = Number(url.searchParams.get('size') ?? 20)

    let items = Array.from(db.incidents.values())
    if (status) items = items.filter((i) => i.status === status)
    if (buildingId) items = items.filter((i) => i.buildingId === buildingId)
    if (mode) items = items.filter((i) => i.mode === mode)

    // Sort by startedAt desc
    items.sort((a, b) => b.startedAt.localeCompare(a.startedAt))

    const totalElements = items.length
    const paginated = items.slice(page * size, page * size + size)

    return HttpResponse.json({
      items: paginated.map((i) => {
        const building = db.buildings.get(i.buildingId)
        const activeHomeCount = homeIdsForBuilding(i.buildingId).filter((homeId) => {
          // In FIRE mode all homes scan, in RESCUE only target
          if (i.mode === 'FIRE') return true
          return homeId === i.ignitionHomeId
        }).length
        return {
          incidentId: i.incidentId,
          buildingId: i.buildingId,
          buildingName: building?.name ?? '',
          address: building?.address ?? '',
          mode: i.mode,
          status: i.status,
          startedAt: i.startedAt,
          endedAt: i.endedAt ?? undefined,
          lastUpdatedAt: i.lastUpdatedAt,
          ignitionHomeId: i.ignitionHomeId,
          activeHomeCount: i.status === 'ACTIVE' ? activeHomeCount : 0,
          signalLoss: i.signalLoss,
        }
      }),
      page,
      size,
      totalElements,
      totalPages: Math.ceil(totalElements / size) || 1,
    })
  }),

  // GET /incidents/{incidentId}
  http.get('*/api/v1/incidents/:incidentId', ({ params }) => {
    const id = Number(params.incidentId)
    const incident = db.incidents.get(id)
    if (!incident) {
      return HttpResponse.json(
        { error: { code: 'INCIDENT_NOT_FOUND', message: '이벤트 없음', details: {} } },
        { status: 404 },
      )
    }

    return HttpResponse.json({
      incidentId: incident.incidentId,
      buildingId: incident.buildingId,
      mode: incident.mode,
      status: incident.status,
      startedAt: incident.startedAt,
      lastUpdatedAt: incident.lastUpdatedAt,
      endedAt: incident.endedAt,
      endedBy: incident.endedBy,
      ignitionHomeId: incident.ignitionHomeId,
      snapshots: incident.snapshots,
    })
  }),

  // POST /incidents/{incidentId}/close
  http.post('*/api/v1/incidents/:incidentId/close', ({ params }) => {
    const id = Number(params.incidentId)
    const incident = db.incidents.get(id)
    if (!incident) {
      return HttpResponse.json(
        { error: { code: 'INCIDENT_NOT_FOUND', message: '이벤트 없음', details: {} } },
        { status: 404 },
      )
    }

    const endedAt = now()
    incident.status = 'CLOSED'
    incident.endedAt = endedAt
    incident.lastUpdatedAt = endedAt

    // Clear activeIncidentId on building
    const building = db.buildings.get(incident.buildingId)
    if (building) building.activeIncidentId = null

    return HttpResponse.json({ incidentId: id, status: 'CLOSED', endedAt })
  }),

  // POST /homes/{homeId}/rescue/start
  http.post('*/api/v1/homes/:homeId/rescue/start', async ({ params, request }) => {
    const homeId = params.homeId as string
    await request.json()

    const home = db.homes.get(homeId)
    if (!home) {
      return HttpResponse.json(
        { error: { code: 'HOME_NOT_FOUND', message: '세대 없음', details: {} } },
        { status: 404 },
      )
    }

    // Building-level single active incident constraint
    const existing = activeIncidentForBuilding(home.buildingId)
    if (existing) {
      return HttpResponse.json(
        {
          error: {
            code: 'INCIDENT_ALREADY_ACTIVE',
            message: '해당 건물에 이미 진행 중인 이벤트가 있습니다.',
            details: { incidentId: existing.incidentId },
          },
        },
        { status: 409 },
      )
    }

    const incidentId = db.genIncidentId()
    const startedAt = now()

    const incident = {
      incidentId,
      buildingId: home.buildingId,
      mode: 'RESCUE' as IncidentMode,
      status: 'ACTIVE' as IncidentStatus,
      startedAt,
      endedAt: null,
      lastUpdatedAt: startedAt,
      endedBy: null,
      ignitionHomeId: homeId,
      signalLoss: false,
      snapshots: [],
    }
    db.incidents.set(incidentId, incident)

    const building = db.buildings.get(home.buildingId)
    if (building) building.activeIncidentId = incidentId

    return HttpResponse.json(
      { incidentId, homeId, mode: 'RESCUE', startedAt },
      { status: 202 },
    )
  }),
]
