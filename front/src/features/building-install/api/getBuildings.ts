import { apiClient } from '@/lib/apiClient'
import type { Pagination } from '@/types/api'
import type { Building } from '@/types/building'

type GetBuildingsParams = {
  query?: string
  page?: number
  size?: number
}

export async function getBuildings(params: GetBuildingsParams = {}): Promise<Pagination<Building>> {
  const res = await apiClient.get<Pagination<Building>>('/buildings', {
    params: { query: params.query || undefined, page: params.page ?? 0, size: params.size ?? 20 },
  })
  return res.data
}
