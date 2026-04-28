import { apiClient } from '@/lib/apiClient'
import type { BuildingCreateRequest, BuildingCreateResponse } from '@/types/building'

export async function createBuilding(data: BuildingCreateRequest): Promise<BuildingCreateResponse> {
  const res = await apiClient.post<BuildingCreateResponse>('/buildings', data)
  return res.data
}
