import { apiClient } from '@/lib/apiClient'
import type { Pagination } from '@/types/api'
import type { Incident } from '@/types/incident'

export async function getActiveIncidents(): Promise<Pagination<Incident>> {
  const res = await apiClient.get<Pagination<Incident>>('/incidents', {
    params: { status: 'ACTIVE', page: 0, size: 20 },
  })
  return res.data
}
