import { http, HttpResponse } from 'msw'
import { db, now } from '@/mocks/db'
import type { BaselineTriggerReason } from '@/types/baseline'

export const baselineHandlers = [
  // POST /homes/{homeId}/baseline/trigger
  http.post('*/api/v1/homes/:homeId/baseline/trigger', async ({ params, request }) => {
    const homeId = params.homeId as string
    const { reason } = (await request.json()) as { reason: BaselineTriggerReason }

    const existing = db.baselines.get(homeId)
    const version = (existing?.baselineVersion ?? 0) + 1
    const calibratedAt = now()

    const newEntry = {
      baselineVersion: version,
      calibratedAt,
      varianceExplained: 0.8 + Math.random() * 0.15,
      status: 'ACTIVE' as const,
      triggerReason: reason,
    }

    if (existing) {
      existing.history.unshift({ ...newEntry })
      existing.baselineVersion = version
      existing.calibratedAt = calibratedAt
      existing.varianceExplained = newEntry.varianceExplained
    } else {
      db.baselines.set(homeId, {
        homeId,
        baselineVersion: version,
        calibratedAt,
        nLinks: 6,
        nSubcarriers: 56,
        nModes: 3,
        varianceExplained: newEntry.varianceExplained,
        status: 'ACTIVE',
        history: [newEntry],
      })
    }

    return HttpResponse.json(
      { homeId, sessionId: crypto.randomUUID(), triggeredAt: calibratedAt },
      { status: 202 },
    )
  }),

  // GET /homes/{homeId}/baseline
  http.get('*/api/v1/homes/:homeId/baseline', ({ params }) => {
    const homeId = params.homeId as string
    const baseline = db.baselines.get(homeId)
    if (!baseline) {
      return HttpResponse.json(
        { error: { code: 'BASELINE_NOT_FOUND', message: 'Baseline 없음', details: {} } },
        { status: 404 },
      )
    }

    return HttpResponse.json({
      homeId: baseline.homeId,
      baselineVersion: baseline.baselineVersion,
      calibratedAt: baseline.calibratedAt,
      nLinks: baseline.nLinks,
      nSubcarriers: baseline.nSubcarriers,
      nModes: baseline.nModes,
      varianceExplained: baseline.varianceExplained,
      status: baseline.status,
    })
  }),

  // GET /homes/{homeId}/baseline/history
  http.get('*/api/v1/homes/:homeId/baseline/history', ({ params, request }) => {
    const homeId = params.homeId as string
    const url = new URL(request.url)
    const page = Number(url.searchParams.get('page') ?? 0)
    const size = Number(url.searchParams.get('size') ?? 20)

    const baseline = db.baselines.get(homeId)
    const history = baseline?.history ?? []
    const totalElements = history.length
    const items = history.slice(page * size, page * size + size)

    return HttpResponse.json({
      items,
      page,
      size,
      totalElements,
      totalPages: Math.ceil(totalElements / size) || 1,
    })
  }),
]
