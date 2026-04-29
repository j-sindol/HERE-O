import { apiClient } from '@/lib/apiClient'
import type { IsoDateTime } from '@/types/api'

type Response = {
  nodeId: string
  homeId: string
  espNum: number
  x: number
  y: number
  updatedAt: IsoDateTime
}

export async function updateEspNode(nodeId: string, x: number, y: number): Promise<Response> {
  const res = await apiClient.patch<Response>(`/esp-nodes/${nodeId}`, { x, y })
  return res.data
}
