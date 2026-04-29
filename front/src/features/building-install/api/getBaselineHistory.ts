import { apiClient } from '@/lib/apiClient'
import type { BaselineHistoryItem } from '@/types/baseline'
import type { Pagination } from '@/types/api'

export async function getBaselineHistory(
  homeId: string,
  page = 0,
  size = 20,
): Promise<Pagination<BaselineHistoryItem>> {
  const res = await apiClient.get<Pagination<BaselineHistoryItem>>(
    `/homes/${homeId}/baseline/history`,
    { params: { page, size } },
  )
  return res.data
}
