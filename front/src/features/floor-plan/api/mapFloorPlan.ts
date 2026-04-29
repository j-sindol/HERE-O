import { apiClient } from '@/lib/apiClient'

export async function mapFloorPlan(
  buildingId: number,
  floorNumber: number,
  floorPlanId: number,
): Promise<void> {
  await apiClient.post(`/buildings/${buildingId}/floors/${floorNumber}/plan`, { floorPlanId })
}
