import { apiClient } from '@/lib/apiClient'

export async function closeIncident(incidentId: number): Promise<void> {
  await apiClient.post(`/incidents/${incidentId}/close`)
}
