import { apiClient } from '@/lib/apiClient'

export async function deleteBuilding(buildingId: number): Promise<void> {
  await apiClient.delete(`/buildings/${buildingId}`)
}
