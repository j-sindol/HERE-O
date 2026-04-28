import { useActiveIncidents } from './hooks/useActiveIncidents'
import { useFireBuildingsTopic } from './hooks/useFireBuildingsTopic'
import { IncidentList } from './components/IncidentList'
import { useIncidentsStore } from '@/stores/incidentsStore'

export function AdminMain() {
  useActiveIncidents()
  useFireBuildingsTopic()

  const count = useIncidentsStore((s) => s.items.length)

  return (
    <div className="flex flex-1 flex-col p-6">
      <div className="mb-6 flex items-baseline gap-3">
        <h2 className="text-xl font-semibold text-text-primary">진행 중인 이벤트</h2>
        {count > 0 && (
          <span className="rounded-full bg-status-fire/20 px-2 py-0.5 text-[12px] font-bold text-status-fire">
            {count}
          </span>
        )}
      </div>
      <IncidentList />
    </div>
  )
}
