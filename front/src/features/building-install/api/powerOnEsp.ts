import { apiClient } from '@/lib/apiClient'

type Response = {
  homeId: string
  espPowerOnPublished: boolean
}

export async function powerOnEsp(homeId: string): Promise<Response> {
  const res = await apiClient.post<Response>(`/homes/${homeId}/esp-nodes/power-on`)
  return res.data
}
