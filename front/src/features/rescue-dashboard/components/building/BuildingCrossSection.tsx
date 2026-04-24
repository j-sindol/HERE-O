import type { Status } from '../../types'
import { useDashboardStore } from '../../stores/dashboardStore'
import { useBuilding } from '../../hooks/useBuilding'
import { FloorStrip } from './FloorStrip'

const LABEL_COLOR: Record<Status, string> = {
  critical: 'text-status-critical',
  person: 'text-status-person',
  fire: 'text-status-fire',
  clear: 'text-status-clear',
  unknown: 'text-text-muted',
}

export function BuildingCrossSection() {
  const selectFloor = useDashboardStore((s) => s.selectFloor)
  const openRoomFromBuilding = useDashboardStore((s) => s.openRoomFromBuilding)
  const building = useBuilding()
  const floors = [...building.floors].sort((a, b) => b.id - a.id)

  return (
    <div className="flex h-full w-full items-center justify-center overflow-hidden bg-surface-map px-10 py-8">
      <div className="flex w-full max-w-[680px] gap-3">
        {/* Floor label column — clicking goes to floor plan view */}
        <div className="flex flex-col">
          {floors.map((floor) => (
            <button
              key={floor.id}
              onClick={() => selectFloor(floor.id)}
              className={`flex h-[95px] w-8 items-center justify-center text-[12px] font-bold tabular-nums transition hover:opacity-70 ${LABEL_COLOR[floor.status]}`}
            >
              {floor.label}
            </button>
          ))}
        </div>

        {/* Building cross-section strips */}
        <div
          className="flex flex-1 flex-col overflow-hidden"
          style={{ border: '1px solid #2a405a' }}
        >
          {floors.map((floor) => (
            <div key={floor.id} className="h-[95px]">
              <FloorStrip
                floor={floor}
                onSelect={() => selectFloor(floor.id)}
                onRoomSelect={(roomId) => openRoomFromBuilding(floor.id, roomId)}
              />
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
