import { http, HttpResponse } from 'msw'
import { db, now, espNodesForHome } from '@/mocks/db'

export const deviceHandlers = [
  // POST /homes/{homeId}/rpi
  http.post('*/api/v1/homes/:homeId/rpi', async ({ params, request }) => {
    const homeId = params.homeId as string
    const { rpiDeviceId } = (await request.json()) as { rpiDeviceId: string }

    const home = db.homes.get(homeId)
    if (!home) {
      return HttpResponse.json(
        { error: { code: 'HOME_NOT_FOUND', message: '세대 없음', details: {} } },
        { status: 404 },
      )
    }

    home.rpiDeviceId = rpiDeviceId

    return HttpResponse.json(
      {
        homeId,
        rpi: { rpiDeviceId },
        registeredAt: now(),
        homeAssignmentPublished: true,
      },
      { status: 201 },
    )
  }),

  // POST /homes/{homeId}/esp-nodes
  http.post('*/api/v1/homes/:homeId/esp-nodes', async ({ params, request }) => {
    const homeId = params.homeId as string
    const { nodes } = (await request.json()) as {
      nodes: { nodeId: string; espNum: number; x: number; y: number }[]
    }

    const home = db.homes.get(homeId)
    if (!home) {
      return HttpResponse.json(
        { error: { code: 'HOME_NOT_FOUND', message: '세대 없음', details: {} } },
        { status: 404 },
      )
    }

    if (!home.homePlanId) {
      return HttpResponse.json(
        { error: { code: 'HOME_PLAN_NOT_ASSIGNED', message: '도면 미매핑', details: {} } },
        { status: 409 },
      )
    }

    // Validate: duplicate espNum or nodeId
    const existingEspNums = espNodesForHome(homeId).map((e) => e.espNum)
    const existingNodeIds = espNodesForHome(homeId).map((e) => e.nodeId)
    for (const node of nodes) {
      if (existingEspNums.includes(node.espNum) || existingNodeIds.includes(node.nodeId)) {
        return HttpResponse.json(
          { error: { code: 'ESP_DUPLICATE', message: `중복 espNum 또는 nodeId: ${node.nodeId}`, details: {} } },
          { status: 409 },
        )
      }
    }

    const registeredAt = now()
    for (const node of nodes) {
      db.espNodes.set(node.nodeId, { ...node, homeId })
    }

    return HttpResponse.json(
      {
        homeId,
        nodes: nodes.map((n) => ({ ...n, registeredAt })),
        layoutPublished: true,
      },
      { status: 201 },
    )
  }),

  // PATCH /esp-nodes/{nodeId}
  http.patch('*/api/v1/esp-nodes/:nodeId', async ({ params, request }) => {
    const nodeId = params.nodeId as string
    const { x, y } = (await request.json()) as { x: number; y: number }

    const node = db.espNodes.get(nodeId)
    if (!node) {
      return HttpResponse.json(
        { error: { code: 'ESP_NOT_FOUND', message: 'ESP 없음', details: {} } },
        { status: 404 },
      )
    }

    node.x = x
    node.y = y

    return HttpResponse.json({
      nodeId,
      homeId: node.homeId,
      espNum: node.espNum,
      x,
      y,
      updatedAt: now(),
    })
  }),

  // DELETE /esp-nodes/{nodeId}
  http.delete('*/api/v1/esp-nodes/:nodeId', ({ params }) => {
    const nodeId = params.nodeId as string
    if (!db.espNodes.has(nodeId)) {
      return HttpResponse.json(
        { error: { code: 'ESP_NOT_FOUND', message: 'ESP 없음', details: {} } },
        { status: 404 },
      )
    }
    db.espNodes.delete(nodeId)
    return new HttpResponse(null, { status: 204 })
  }),

  // POST /homes/{homeId}/fire-sensor
  http.post('*/api/v1/homes/:homeId/fire-sensor', async ({ params, request }) => {
    const homeId = params.homeId as string
    const { serialNumber } = (await request.json()) as { serialNumber: string }

    const home = db.homes.get(homeId)
    if (!home) {
      return HttpResponse.json(
        { error: { code: 'HOME_NOT_FOUND', message: '세대 없음', details: {} } },
        { status: 404 },
      )
    }

    home.fireSensorSerial = serialNumber

    return HttpResponse.json(
      {
        homeId,
        fireSensor: { serialNumber },
        registeredAt: now(),
        homeAssignmentPublished: true,
      },
      { status: 201 },
    )
  }),

  // DELETE /homes/{homeId}/fire-sensor
  http.delete('*/api/v1/homes/:homeId/fire-sensor', ({ params }) => {
    const homeId = params.homeId as string
    const home = db.homes.get(homeId)
    if (home) home.fireSensorSerial = null
    return new HttpResponse(null, { status: 204 })
  }),
]
