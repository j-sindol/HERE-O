import { useStompSubscription } from '@/hooks/useStompSubscription'
import { useIncidentsStore } from '@/stores/incidentsStore'
import type { FireBuildingsSnapshot } from '@/types/ws'

const TOPIC = '/topic/fire-buildings'

export function useFireBuildingsTopic() {
  const setSnapshot = useIncidentsStore((s) => s.setSnapshot)

  useStompSubscription(TOPIC, (envelope) => {
    if (envelope.type !== 'FIRE_BUILDINGS_SNAPSHOT') return
    const snap = envelope as unknown as FireBuildingsSnapshot
    setSnapshot(snap.data.items)
  })
}
