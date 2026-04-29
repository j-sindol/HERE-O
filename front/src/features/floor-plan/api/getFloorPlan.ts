import { apiClient } from '@/lib/apiClient'
import type { FloorPlan } from '@/types/floorPlan'

export async function getFloorPlan(floorPlanId: number): Promise<FloorPlan> {
  const res = await apiClient.get<FloorPlan>(`/floor-plans/${floorPlanId}`)
  return res.data
}
