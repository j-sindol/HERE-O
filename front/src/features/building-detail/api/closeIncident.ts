import { apiClient } from '@/lib/apiClient'
import type { IncidentStatus } from '@/types/incident'
import type { IsoDateTime } from '@/types/api'

type CloseIncidentResponse = {
  incidentId: number
  status: IncidentStatus
  endedAt: IsoDateTime
}

export async function closeIncident(incidentId: number): Promise<CloseIncidentResponse> {
  const res = await apiClient.post<CloseIncidentResponse>(`/incidents/${incidentId}/close`)
  return res.data
}
