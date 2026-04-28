import { apiClient } from '@/lib/apiClient'
import type { PresignedUrlRequest, PresignedUrlResponse } from '@/types/floorPlan'

export async function issuePresignedUrl(data: PresignedUrlRequest): Promise<PresignedUrlResponse> {
  const res = await apiClient.post<PresignedUrlResponse>('/floor-plans/presigned-url', data)
  return res.data
}
