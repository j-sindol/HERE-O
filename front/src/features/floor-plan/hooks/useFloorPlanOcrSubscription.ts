import { useEffect, useLayoutEffect, useRef } from 'react'
import { subscribe } from '@/lib/stompClient'
import type { FloorPlanOcrUpdated } from '@/types/ws'

/**
 * Subscribe to `/topic/buildings/{buildingId}/floor-plans`.
 * Calls `onUpdate` whenever an OCR result push arrives for this building.
 * No-op when buildingId is null. Unsubscribes on unmount or buildingId change.
 */
export function useFloorPlanOcrSubscription(
  buildingId: number | null,
  onUpdate: (payload: FloorPlanOcrUpdated) => void,
): void {
  const onUpdateRef = useRef(onUpdate)
  useLayoutEffect(() => {
    onUpdateRef.current = onUpdate
  })

  useEffect(() => {
    if (buildingId === null) return
    return subscribe(`/topic/buildings/${buildingId}/floor-plans`, (envelope) => {
      if (envelope.type !== 'FLOOR_PLAN_OCR_UPDATED') return
      onUpdateRef.current(envelope as unknown as FloorPlanOcrUpdated)
    })
  }, [buildingId])
}
