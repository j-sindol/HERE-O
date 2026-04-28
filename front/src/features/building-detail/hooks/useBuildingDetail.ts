import { useEffect } from 'react'
import { getBuildingDetail } from '@/features/building-detail/api/getBuildingDetail'
import { useBuildingDetailStore } from '@/stores/buildingDetailStore'
import { handleApiError } from '@/lib/handleApiError'

export function useBuildingDetail(buildingId: number) {
  const setDetail = useBuildingDetailStore((s) => s.setDetail)
  const reset = useBuildingDetailStore((s) => s.reset)

  useEffect(() => {
    getBuildingDetail(buildingId).then(setDetail).catch(handleApiError)
    return () => reset()
  }, [buildingId, setDetail, reset])
}
