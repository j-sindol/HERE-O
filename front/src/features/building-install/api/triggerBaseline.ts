import { apiClient } from '@/lib/apiClient'
import type { BaselineTriggerReason, BaselineTriggerResponse } from '@/types/baseline'

export async function triggerBaseline(
  homeId: string,
  reason: BaselineTriggerReason,
): Promise<BaselineTriggerResponse> {
  const res = await apiClient.post<BaselineTriggerResponse>(`/homes/${homeId}/baseline/trigger`, {
    reason,
  })
  return res.data
}
