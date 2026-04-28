import { useCallback, useEffect } from 'react'
import { getBuildingDetail } from '@/features/building-detail/api/getBuildingDetail'
import { useBuildingDetailStore } from '@/stores/buildingDetailStore'
import { handleApiError } from '@/lib/handleApiError'

export function useBuildingDetail(buildingId: number) {
  const setDetail = useBuildingDetailStore((s) => s.setDetail)
  const reset = useBuildingDetailStore((s) => s.reset)

  const refresh = useCallback(() => {
    getBuildingDetail(buildingId).then(setDetail).catch(handleApiError)
  }, [buildingId, setDetail])

  useEffect(() => {
    refresh()
    return () => reset()
  }, [refresh, reset])

  return { refresh }
}
