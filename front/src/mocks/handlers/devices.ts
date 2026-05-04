import { http, HttpResponse } from 'msw'
import { db, now, espNodesForHome } from '@/mocks/db'

// espNodes Map key: `${homeId}:${espNum}`
function espKey(homeId: string, espNum: number) {
  return `${homeId}:${espNum}`
}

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
      { homeId, rpi: { rpiDeviceId }, registeredAt: now(), homeAssignmentPublished: true },
      { status: 201 },
    )
  }),

  // POST /homes/{homeId}/esp-nodes
  http.post('*/api/v1/homes/:homeId/esp-nodes', async ({ params, request }) => {
    const homeId = params.homeId as string
    const { nodes } = (await request.json()) as {
      nodes: { espNum: number; x: number; y: number }[]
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

    // Validate: duplicate espNum
    const existingEspNums = espNodesForHome(homeId).map((e) => e.espNum)
    for (const node of nodes) {
      if (existingEspNums.includes(node.espNum)) {
        return HttpResponse.json(
          { error: { code: 'ESP_DUPLICATE', message: `중복 espNum: ${node.espNum}`, details: {} } },
          { status: 409 },
        )
      }
    }

    const registeredAt = now()
    for (const node of nodes) {
      db.espNodes.set(espKey(homeId, node.espNum), { ...node, homeId })
    }

    return HttpResponse.json(
      { homeId, nodes: nodes.map((n) => ({ ...n, registeredAt })), layoutPublished: true },
      { status: 201 },
    )
  }),

  // PATCH /homes/{homeId}/esp-nodes/{espNum}
  http.patch('*/api/v1/homes/:homeId/esp-nodes/:espNum', async ({ params, request }) => {
    const homeId = params.homeId as string
    const espNum = Number(params.espNum)
    const { x, y } = (await request.json()) as { x: number; y: number }

    const key = espKey(homeId, espNum)
    const node = db.espNodes.get(key)
    if (!node) {
      return HttpResponse.json(
        { error: { code: 'ESP_NOT_FOUND', message: 'ESP 없음', details: {} } },
        { status: 404 },
      )
    }

    node.x = x
    node.y = y

    return HttpResponse.json({ homeId, espNum, x, y, updatedAt: now() })
  }),

  // DELETE /homes/{homeId}/esp-nodes/{espNum}
  http.delete('*/api/v1/homes/:homeId/esp-nodes/:espNum', ({ params }) => {
    const homeId = params.homeId as string
    const espNum = Number(params.espNum)
    const key = espKey(homeId, espNum)
    if (!db.espNodes.has(key)) {
      return HttpResponse.json(
        { error: { code: 'ESP_NOT_FOUND', message: 'ESP 없음', details: {} } },
        { status: 404 },
      )
    }
    db.espNodes.delete(key)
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
      { homeId, fireSensor: { serialNumber }, registeredAt: now(), homeAssignmentPublished: true },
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
