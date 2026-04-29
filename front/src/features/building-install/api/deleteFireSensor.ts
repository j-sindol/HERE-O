import { apiClient } from '@/lib/apiClient'

export async function deleteFireSensor(homeId: string): Promise<void> {
  await apiClient.delete(`/homes/${homeId}/fire-sensor`)
}
