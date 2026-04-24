import { useDashboardStore } from '../../stores/dashboardStore'
import { useBuilding } from '../../hooks/useBuilding'
import { RoomRightPanel } from './RoomRightPanel'
import { SimpleRoomPlan } from './SimpleRoomPlan'
import { UnitFloorPlan } from './UnitFloorPlan'

export function RoomDetailView() {
  const view = useDashboardStore((s) => s.view)
  const building = useBuilding()

  if (view.mode !== 'room') return null
  const floor = building.floors.find((f) => f.id === view.floorId)
  const room = floor?.rooms.find((r) => r.id === view.roomId)

  if (!floor || !room) return null

  return (
    <>
      <div className="relative flex flex-1 items-center justify-center overflow-hidden bg-surface-map p-6">
        {room.layoutType ? <UnitFloorPlan room={room} /> : <SimpleRoomPlan room={room} />}
      </div>
      <RoomRightPanel />
    </>
  )
}
