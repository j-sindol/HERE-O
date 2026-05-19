import { http, HttpResponse } from 'msw'
import { db, now, DUMMY_POLYGON_HOME, DUMMY_POLYGON_FLOOR } from '@/mocks/db'
import { mockPublish } from '@/mocks/mockTransport'
import type { FloorPlanCategory } from '@/types/floorPlan'

const MOCK_S3_BASE = 'https://mock-s3.example.com'

export const floorPlanHandlers = [
  // POST /floor-plans/presigned-url
  http.post('*/api/v1/floor-plans/presigned-url', async ({ request }) => {
    const body = (await request.json()) as {
      buildingId: number
      category: FloorPlanCategory
      typeCode: string
      fileName: string
      contentType: string
    }

    const floorPlanId = db.genFloorPlanId()
    const prefix = body.category === 'FLOOR' ? 'FP' : 'HP'
    const planRef = `${prefix}-${body.buildingId}-${body.typeCode}`
    const s3Key = `floor_plans/${floorPlanId}/plan.${body.fileName.split('.').pop()}`
    const s3ImageUrl = `${MOCK_S3_BASE}/${s3Key}`
    const createdAt = now()

    db.floorPlans.set(floorPlanId, {
      floorPlanId,
      buildingId: body.buildingId,
      category: body.category,
      typeCode: body.typeCode,
      planRef,
      ocrStatus: 'PENDING_UPLOAD',
      s3ImageUrl,
      polygonJson: null,
      displayOverlayUrl: null,
      zoneIndexUrl: null,
      zoneIndexMap: null,
      createdAt,
      updatedAt: createdAt,
    })

    return HttpResponse.json({
      floorPlanId,
      planRef,
      presignedUrl: `${MOCK_S3_BASE}/presigned/${s3Key}?X-Amz-Mock=true`,
      s3Key,
      expiresIn: 300,
    })
  }),

  // PUT mock-s3 presigned upload — just return 200
  http.put(`${MOCK_S3_BASE}/presigned/*`, () => {
    return new HttpResponse(null, { status: 200 })
  }),

  // POST /floor-plans/{floorPlanId}/commit
  http.post('*/api/v1/floor-plans/:floorPlanId/commit', ({ params }) => {
    const id = Number(params.floorPlanId)
    const plan = db.floorPlans.get(id)
    if (!plan) {
      return HttpResponse.json(
        { error: { code: 'FLOOR_PLAN_NOT_FOUND', message: '도면 없음', details: {} } },
        { status: 404 },
      )
    }

    plan.ocrStatus = 'PROCESSING'
    plan.updatedAt = now()

    // Simulate OCR completing after 1.5 seconds + STOMP push
    setTimeout(() => {
      const p = db.floorPlans.get(id)
      if (!p) return
      p.ocrStatus = 'DONE'
      p.polygonJson = p.category === 'HOME' ? DUMMY_POLYGON_HOME : DUMMY_POLYGON_FLOOR
      p.updatedAt = new Date().toISOString()
      mockPublish(
        `/topic/buildings/${p.buildingId}/floor-plans`,
        JSON.stringify({
          type: 'FLOOR_PLAN_OCR_UPDATED',
          timestamp: p.updatedAt,
          data: {
            floorPlanId: p.floorPlanId,
            buildingId: p.buildingId,
            ocrStatus: 'DONE',
            mongoDocId: `mock-mongo-${p.floorPlanId}`,
            errorCode: null,
            errorMessage: null,
          },
        }),
      )
    }, 1500)

    return HttpResponse.json(
      { floorPlanId: id, planRef: plan.planRef, ocrStatus: 'PROCESSING' },
      { status: 202 },
    )
  }),

  // GET /floor-plans/{floorPlanId}
  http.get('*/api/v1/floor-plans/:floorPlanId', ({ params }) => {
    const id = Number(params.floorPlanId)
    const plan = db.floorPlans.get(id)
    if (!plan) {
      return HttpResponse.json(
        { error: { code: 'FLOOR_PLAN_NOT_FOUND', message: '도면 없음', details: {} } },
        { status: 404 },
      )
    }

    return HttpResponse.json({
      floorPlanId: plan.floorPlanId,
      buildingId: plan.buildingId,
      category: plan.category,
      typeCode: plan.typeCode,
      planRef: plan.planRef,
      ocrStatus: plan.ocrStatus,
      s3ImageUrl: plan.s3ImageUrl,
      polygonJson: plan.ocrStatus === 'DONE' ? plan.polygonJson : null,
      // Sprint 7: FLOOR pixel overlay
      displayOverlayUrl: plan.displayOverlayUrl,
      zoneIndexUrl: plan.zoneIndexUrl,
      zoneIndexMap: plan.zoneIndexMap,
      createdAt: plan.createdAt,
      updatedAt: plan.updatedAt,
    })
  }),

  // PATCH /homes/{homeId}/plan
  http.patch('*/api/v1/homes/:homeId/plan', async ({ params, request }) => {
    const homeId = params.homeId as string
    const body = (await request.json()) as { floorPlanId?: number; zoneId?: string }

    const home = db.homes.get(homeId)
    if (!home) {
      return HttpResponse.json(
        { error: { code: 'HOME_NOT_FOUND', message: '세대 없음', details: {} } },
        { status: 404 },
      )
    }

    if (body.floorPlanId !== undefined) home.homePlanId = body.floorPlanId
    if (body.zoneId !== undefined) home.floorPlanZoneId = body.zoneId

    const homePlan = home.homePlanId ? db.floorPlans.get(home.homePlanId) : null

    return HttpResponse.json({
      homeId,
      homePlanRef: homePlan?.planRef ?? null,
      floorPlanZoneId: home.floorPlanZoneId,
    })
  }),
]
