import { apiClient } from '@/lib/apiClient'
import type { IsoDateTime } from '@/types/api'

type Response = {
  homeId: string
  espNum: number
  x: number
  y: number
  updatedAt: IsoDateTime
  layoutPublished: boolean
}

export async function updateEspNode(
  homeId: string,
  espNum: number,
  x: number,
  y: number,
): Promise<Response> {
  const res = await apiClient.patch<Response>(`/homes/${homeId}/esp-nodes/${espNum}`, { x, y })
  return res.data
}
