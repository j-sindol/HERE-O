import { http, HttpResponse } from 'msw'
import { db, now, buildBuildingDetailResponse } from '@/mocks/db'

export const buildingHandlers = [
  // POST /buildings
  http.post('*/api/v1/buildings', async ({ request }) => {
    const body = (await request.json()) as {
      name: string
      address: string
      floors: { floorNumber: number; homeCount: number }[]
    }

    const buildingId = db.genBuildingId()
    const createdAt = now()
    const totalHomeCount = body.floors.reduce((s, f) => s + f.homeCount, 0)

    db.buildings.set(buildingId, {
      buildingId,
      name: body.name,
      address: body.address,
      floors: body.floors.map((f) => ({ floorNumber: f.floorNumber, floorPlanId: null })),
      activeIncidentId: null,
      createdAt,
    })

    // Auto-create home records — homeId: HOME-{buildingId}-{floor02d}{seq02d}
    for (const floor of body.floors) {
      for (let seq = 1; seq <= floor.homeCount; seq++) {
        const floorStr = String(floor.floorNumber).padStart(2, '0')
        const seqStr = String(seq).padStart(2, '0')
        const homeId = `HOME-${buildingId}-${floorStr}${seqStr}`
        const homeNumber = `${floor.floorNumber}${seqStr}호`
        db.homes.set(homeId, {
          homeId,
          buildingId,
          floorNumber: floor.floorNumber,
          homeNumber,
          homePlanId: null,
          floorPlanZoneId: null,
          rpiDeviceId: null,
          fireSensorSerial: null,
        })
      }
    }

    return HttpResponse.json(
      {
        buildingId,
        name: body.name,
        address: body.address,
        floorCount: body.floors.length,
        totalHomeCount,
        createdAt,
      },
      { status: 201 },
    )
  }),

  // DELETE /buildings/{buildingId}
  http.delete('*/api/v1/buildings/:buildingId', ({ params }) => {
    const id = Number(params.buildingId)
    db.buildings.delete(id)
    return new HttpResponse(null, { status: 204 })
  }),

  // GET /buildings?query=&page=&size=
  http.get('*/api/v1/buildings', ({ request }) => {
    const url = new URL(request.url)
    const query = (url.searchParams.get('query') ?? '').toLowerCase()
    const page = Number(url.searchParams.get('page') ?? 0)
    const size = Number(url.searchParams.get('size') ?? 20)

    let items = Array.from(db.buildings.values())
    if (query) {
      items = items.filter(
        (b) => b.name.toLowerCase().includes(query) || b.address.toLowerCase().includes(query),
      )
    }

    const totalElements = items.length
    const paginated = items.slice(page * size, page * size + size)

    return HttpResponse.json({
      items: paginated.map((b) => ({
        buildingId: b.buildingId,
        name: b.name,
        address: b.address,
        floorCount: b.floors.length,
        hasActiveIncident: b.activeIncidentId !== null,
      })),
      page,
      size,
      totalElements,
      totalPages: Math.ceil(totalElements / size),
    })
  }),

  // GET /buildings/{buildingId}
  http.get('*/api/v1/buildings/:buildingId', ({ params }) => {
    const id = Number(params.buildingId)
    const detail = buildBuildingDetailResponse(id)
    if (!detail) {
      return HttpResponse.json(
        {
          error: {
            code: 'BUILDING_NOT_FOUND',
            message: '해당 건물이 존재하지 않습니다.',
            details: {},
          },
        },
        { status: 404 },
      )
    }
    return HttpResponse.json(detail)
  }),

  // POST /buildings/{buildingId}/floors/{floorNumber}/plan
  http.post(
    '*/api/v1/buildings/:buildingId/floors/:floorNumber/plan',
    async ({ params, request }) => {
      const buildingId = Number(params.buildingId)
      const floorNumber = Number(params.floorNumber)
      const { floorPlanId } = (await request.json()) as { floorPlanId: number }

      const building = db.buildings.get(buildingId)
      if (!building)
        return HttpResponse.json(
          { error: { code: 'BUILDING_NOT_FOUND', message: '건물 없음', details: {} } },
          { status: 404 },
        )

      const floor = building.floors.find((f) => f.floorNumber === floorNumber)
      if (!floor)
        return HttpResponse.json(
          { error: { code: 'FLOOR_NOT_FOUND', message: '층 없음', details: {} } },
          { status: 404 },
        )

      floor.floorPlanId = floorPlanId
      return new HttpResponse(null, { status: 200 })
    },
  ),
]
