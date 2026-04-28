import { apiClient } from '@/lib/apiClient'
import type { BuildingDetail } from '@/types/building'

export async function getBuildingDetail(buildingId: number): Promise<BuildingDetail> {
  const res = await apiClient.get<BuildingDetail>(`/buildings/${buildingId}`)
  return res.data
}
