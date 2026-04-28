import { apiClient } from '@/lib/apiClient'
import type { CommitFloorPlanResponse } from '@/types/floorPlan'

export async function commitFloorPlan(
  floorPlanId: number,
  imageUrl: string,
): Promise<CommitFloorPlanResponse> {
  const res = await apiClient.post<CommitFloorPlanResponse>(`/floor-plans/${floorPlanId}/commit`, {
    imageUrl,
  })
  return res.data
}
