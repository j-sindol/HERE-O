import { apiClient } from '@/lib/apiClient'
import type { IncidentDetail } from '@/types/incident'

export async function getIncidentDetail(incidentId: number): Promise<IncidentDetail> {
  const res = await apiClient.get<IncidentDetail>(`/incidents/${incidentId}`)
  return res.data
}
