import { useEffect, useLayoutEffect, useRef } from 'react'
import { subscribe } from '@/lib/stompClient'
import { useBuildingDetailStore } from '@/stores/buildingDetailStore'
import type { BuildingLiveSnapshot } from '@/types/ws'

export function useBuildingLiveTopic(buildingId: number, enabled: boolean) {
  const applyLiveSnapshot = useBuildingDetailStore((s) => s.applyLiveSnapshot)

  // Keep ref current so the handler always has the latest applyLiveSnapshot
  const applyRef = useRef(applyLiveSnapshot)
  useLayoutEffect(() => {
    applyRef.current = applyLiveSnapshot
  })

  useEffect(() => {
    if (!enabled) return
    const topic = `/topic/buildings/${buildingId}/live`
    return subscribe(topic, (envelope) => {
      if (envelope.type !== 'BUILDING_LIVE_SNAPSHOT') return
      const snap = envelope as unknown as BuildingLiveSnapshot
      applyRef.current(snap.data.homes)
    })
  }, [buildingId, enabled])
}
