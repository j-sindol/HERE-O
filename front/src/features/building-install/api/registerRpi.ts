import { apiClient } from '@/lib/apiClient'
import type { IsoDateTime } from '@/types/api'

type Response = {
  homeId: string
  rpi: { rpiDeviceId: string }
  registeredAt: IsoDateTime
  homeAssignmentPublished: boolean
}

export async function registerRpi(homeId: string, rpiDeviceId: string): Promise<Response> {
  const res = await apiClient.post<Response>(`/homes/${homeId}/rpi`, { rpiDeviceId })
  return res.data
}
