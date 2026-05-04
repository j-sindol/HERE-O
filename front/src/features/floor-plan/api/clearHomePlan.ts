import { apiClient } from '@/lib/apiClient'

export async function clearHomePlan(homeId: string): Promise<void> {
  await apiClient.delete(`/homes/${homeId}/plan`)
}
