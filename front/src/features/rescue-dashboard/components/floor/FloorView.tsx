import { useDashboardStore } from '../../stores/dashboardStore'
import { useAlerts, useBuilding } from '../../hooks/useBuilding'
import { AlertTicker } from '../shared/AlertTicker'
import { FloorPlan } from './FloorPlan'
import { FloorRightPanel } from './FloorRightPanel'

export function FloorView() {
  const view = useDashboardStore((s) => s.view)
  const openRoomDetail = useDashboardStore((s) => s.openRoomDetail)
  const building = useBuilding()
  const alerts = useAlerts()

  if (view.mode !== 'floor') return null

  const floor = building.floors.find((f) => f.id === view.floorId)
  if (!floor) return null

  return (
    <>
      <div className="flex flex-1 flex-col overflow-hidden">
        <div className="relative flex-1 overflow-hidden bg-surface-map">
          <FloorPlan
            floor={floor}
            selectedRoomId={view.selectedRoomId}
            onSelectRoom={(room) => openRoomDetail(room.id)}
          />
        </div>
        <AlertTicker messages={alerts?.floors[floor.id] ?? []} />
      </div>
      <FloorRightPanel floor={floor} />
    </>
  )
}
