import { apiClient } from '@/lib/apiClient'
import type { IsoDateTime } from '@/types/api'

type Response = {
  homeId: string
  fireSensor: { serialNumber: string }
  registeredAt: IsoDateTime
  homeAssignmentPublished: boolean
}

export async function registerFireSensor(homeId: string, serialNumber: string): Promise<Response> {
  const res = await apiClient.post<Response>(`/homes/${homeId}/fire-sensor`, { serialNumber })
  return res.data
}
