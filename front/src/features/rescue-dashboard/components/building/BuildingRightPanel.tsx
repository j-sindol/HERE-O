import type { Floor, Status } from '../../types'
import { useDashboardStore } from '../../stores/dashboardStore'
import { useBuilding } from '../../hooks/useBuilding'

const STATUS_ORDER: Record<Status, number> = {
  critical: 0,
  fire: 1,
  person: 2,
  unknown: 3,
  clear: 4,
}

const ACCENT: Record<Status, string> = {
  critical: '#FF6B00',
  person: '#F6C90E',
  fire: '#FF4444',
  clear: '#4DD0A0',
  unknown: '#4A5568',
}

const STATUS_LABEL: Record<Status, string> = {
  critical: 'CRITICAL',
  person: 'PERSON',
  fire: 'FIRE',
  clear: 'CLEAR',
  unknown: 'UNKNOWN',
}

export function BuildingRightPanel() {
  const selectFloor = useDashboardStore((s) => s.selectFloor)
  const building = useBuilding()

  const totalOccupants = building.floors.reduce(
    (sum, f) => sum + f.rooms.reduce((s, r) => s + r.occupants, 0),
    0,
  )
  const dangerFloors = building.floors.filter(
    (f) => f.status === 'critical' || f.status === 'fire',
  ).length
  const signalLostFloors = building.floors.filter((f) => f.status === 'unknown').length

  const priorityFloors: Floor[] = [...building.floors]
    .filter((f) => f.status !== 'clear')
    .sort((a, b) => STATUS_ORDER[a.status] - STATUS_ORDER[b.status])

  return (
    <div className="flex w-[300px] flex-shrink-0 flex-col border-l border-border-subtle bg-surface-panel">
      {/* Panel Header */}
      <div className="flex flex-col justify-center border-b border-border-subtle px-4 py-3">
        <h2 className="text-[10px] font-bold uppercase tracking-widest text-text-muted">
          건물 현황
        </h2>
        <p className="mt-0.5 text-[11px] font-semibold text-status-critical">
          {building.floors.length}개층 · 위험 {dangerFloors}층 · 요구조자 {totalOccupants}명
        </p>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-3 gap-2 px-3 pt-3">
        <StatCard value={totalOccupants} label="요구조자" color="#F6C90E" />
        <StatCard value={dangerFloors} label="위험 층" color="#FF4444" />
        <StatCard value={signalLostFloors} label="신호 불량" color="#8A9AB8" />
      </div>

      {/* Priority floor cards */}
      <div className="flex-1 overflow-y-auto scrollbar-thin px-3 py-3 space-y-2">
        {priorityFloors.map((floor) => (
          <button
            key={floor.id}
            onClick={() => selectFloor(floor.id)}
            className="anim-slide-up relative w-full overflow-hidden rounded-md bg-surface-raised text-left transition hover:brightness-125"
          >
            {/* Accent */}
            <div
              className="absolute left-0 top-0 h-full w-[3px]"
              style={{ background: ACCENT[floor.status] }}
            />
            <div className="flex flex-col gap-1.5 px-3 py-3 pl-4">
              <div className="flex items-center gap-2">
                <span className="text-[18px] font-bold text-text-primary">{floor.label}</span>
                <span
                  className="text-[10px] font-bold tracking-wide"
                  style={{ color: ACCENT[floor.status] }}
                >
                  ● {STATUS_LABEL[floor.status]}
                </span>
              </div>
              <p className="text-[11px] text-text-secondary">{floor.summary}</p>
              <div className="mt-1 flex justify-end">
                <span
                  className="rounded px-3 py-1 text-[10px] font-semibold text-action-secondary"
                  style={{
                    background: '#1a2d4a',
                    border: '1px solid rgba(78,136,246,0.4)',
                  }}
                >
                  층 도면 보기
                </span>
              </div>
            </div>
          </button>
        ))}
      </div>
    </div>
  )
}

function StatCard({ value, label, color }: { value: number; label: string; color: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-0.5 rounded-md border border-border-subtle bg-surface-raised py-2">
      <span className="text-[22px] font-bold tabular-nums" style={{ color }}>
        {value}
      </span>
      <span className="text-[10px] font-medium text-text-muted">{label}</span>
    </div>
  )
}
