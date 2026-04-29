import { apiClient } from '@/lib/apiClient'
import type { Incident, IncidentMode, IncidentStatus } from '@/types/incident'
import type { Pagination } from '@/types/api'

type Params = {
  status?: IncidentStatus
  buildingId?: number
  mode?: IncidentMode
  from?: string
  to?: string
  page?: number
  size?: number
}

export async function getIncidents(params: Params = {}): Promise<Pagination<Incident>> {
  const res = await apiClient.get<Pagination<Incident>>('/incidents', { params })
  return res.data
}
