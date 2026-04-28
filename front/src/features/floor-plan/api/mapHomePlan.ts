import { apiClient } from '@/lib/apiClient'

type Request = {
  floorPlanId?: number
  zoneId?: string
}

type Response = {
  homeId: string
  homePlanRef: string | null
  floorPlanZoneId: string | null
}

export async function mapHomePlan(homeId: string, data: Request): Promise<Response> {
  const res = await apiClient.patch<Response>(`/homes/${homeId}/plan`, data)
  return res.data
}
