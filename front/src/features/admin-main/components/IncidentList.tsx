import { useIncidentsStore } from '@/stores/incidentsStore'
import { IncidentCard } from './IncidentCard'

export function IncidentList() {
  const items = useIncidentsStore((s) => s.items)
  const loaded = useIncidentsStore((s) => s.loaded)

  if (!loaded) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <span className="text-sm text-text-muted">불러오는 중…</span>
      </div>
    )
  }

  if (items.length === 0) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-2 py-20">
        <span className="text-[32px]">✓</span>
        <span className="text-[15px] font-semibold text-text-primary">진행 중인 이벤트 없음</span>
        <span className="text-sm text-text-secondary">현재 화재·구조 이벤트가 없습니다.</span>
      </div>
    )
  }

  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {items.map((incident) => (
        <IncidentCard key={incident.incidentId} incident={incident} />
      ))}
    </div>
  )
}
