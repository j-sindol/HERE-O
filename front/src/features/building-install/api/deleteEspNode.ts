import { apiClient } from '@/lib/apiClient'

export async function deleteEspNode(nodeId: string): Promise<void> {
  await apiClient.delete(`/esp-nodes/${nodeId}`)
}
