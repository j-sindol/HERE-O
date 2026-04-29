import { apiClient } from '@/lib/apiClient'
import type { Baseline } from '@/types/baseline'

export async function getBaseline(homeId: string): Promise<Baseline> {
  const res = await apiClient.get<Baseline>(`/homes/${homeId}/baseline`)
  return res.data
}
