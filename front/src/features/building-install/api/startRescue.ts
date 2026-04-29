import { apiClient } from '@/lib/apiClient'
import type { IsoDateTime } from '@/types/api'

type Response = {
  incidentId: number
  homeId: string
  mode: 'RESCUE'
  startedAt: IsoDateTime
}

export async function startRescue(homeId: string): Promise<Response> {
  const res = await apiClient.post<Response>(`/homes/${homeId}/rescue/start`, {
    reason: 'MISSING_PERSON',
  })
  return res.data
}
