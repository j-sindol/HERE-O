import { apiClient } from '@/lib/apiClient'

export async function deleteEspNode(homeId: string, espNum: number): Promise<void> {
  await apiClient.delete(`/homes/${homeId}/esp-nodes/${espNum}`)
}
