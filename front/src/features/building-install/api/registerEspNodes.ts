import { apiClient } from '@/lib/apiClient'
import type { IsoDateTime } from '@/types/api'

type EspNodeInput = {
  nodeId: string
  espNum: number
  x: number
  y: number
}

type RegisteredNode = EspNodeInput & { registeredAt: IsoDateTime }

type Response = {
  homeId: string
  nodes: RegisteredNode[]
  layoutPublished: boolean
}

export async function registerEspNodes(homeId: string, nodes: EspNodeInput[]): Promise<Response> {
  const res = await apiClient.post<Response>(`/homes/${homeId}/esp-nodes`, { nodes })
  return res.data
}
