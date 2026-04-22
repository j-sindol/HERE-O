import { useEffect, useMemo, useState } from 'react'
import { FLOORS, TICKER } from '../data/buildingData'
import type { Floor, Room } from '../types'
import { AlertTicker } from './AlertTicker'
import { BuildingOverview } from './BuildingOverview'
import { FloorPlan, FloorPlanLegend } from './FloorPlan'
import { PriorityPanel } from './PriorityPanel'
import { RoomDetailPanel } from './RoomDetailPanel'
import { RoomInterior } from './RoomInterior'
import { TopBar } from './TopBar'

type View =
  | { mode: 'building' }
  | { mode: 'floor'; floorId: number; selectedRoomId: string | null }
  | { mode: 'interior'; floorId: number; roomId: string }

export function RescueDashboard() {
  const [view, setView] = useState<View>({ mode: 'building' })
  const [dispatched, setDispatched] = useState<string[]>([])
  const [time, setTime] = useState(new Date())
  const [toast, setToast] = useState<string | null>(null)

  useEffect(() => {
    const t = setInterval(() => setTime(new Date()), 1000)
    return () => clearInterval(t)
  }, [])

  const activeSensors = useMemo(
    () =>
      FLOORS.flatMap((f) => f.rooms)
        .filter((r) => r.signal > 0 && r.type === 'room').length,
    [],
  )

  const incidentDuration = useMemo(() => {
    const base = new Date()
    base.setMinutes(base.getMinutes() - 14)
    const diff = Math.floor((time.getTime() - base.getTime()) / 1000)
    const m = Math.floor(diff / 60)
      .toString()
      .padStart(2, '0')
    const s = (diff % 60).toString().padStart(2, '0')
    return `${m}:${s}`
  }, [time])

  const activeFloor: Floor | null = useMemo(() => {
    if (view.mode === 'building') return null
    return FLOORS.find((f) => f.id === view.floorId) || null
  }, [view])

  const selectedRoom: Room | null = useMemo(() => {
    if (view.mode === 'floor' && view.selectedRoomId && activeFloor) {
      return activeFloor.rooms.find((r) => r.id === view.selectedRoomId) || null
    }
    if (view.mode === 'interior' && activeFloor) {
      return activeFloor.rooms.find((r) => r.id === view.roomId) || null
    }
    return null
  }, [view, activeFloor])

  const handleDispatch = (roomId: string) => {
    if (dispatched.includes(roomId)) return
    setDispatched((prev) => [...prev, roomId])
    setToast(`구조팀 파견 요청 완료 — ${roomId}`)
    setTimeout(() => setToast(null), 2500)
  }

  const handleOpenFloor = (floorId: number) => {
    setView({ mode: 'floor', floorId, selectedRoomId: null })
  }

  const handleSelectRoomFromOverview = (floor: Floor, room: Room) => {
    if (room.type !== 'room') return
    setView({ mode: 'floor', floorId: floor.id, selectedRoomId: room.id })
  }

  const handleSelectRoomFromFloor = (room: Room) => {
    if (view.mode !== 'floor') return
    setView({ mode: 'floor', floorId: view.floorId, selectedRoomId: room.id })
  }

  const handleSelectFromPriority = (floor: Floor, room: Room) => {
    setView({ mode: 'floor', floorId: floor.id, selectedRoomId: room.id })
  }

  const handleOpenInterior = () => {
    if (view.mode !== 'floor' || !view.selectedRoomId) return
    setView({ mode: 'interior', floorId: view.floorId, roomId: view.selectedRoomId })
  }

  const handleBack = () => {
    if (view.mode === 'interior') {
      setView({ mode: 'floor', floorId: view.floorId, selectedRoomId: view.roomId })
    } else if (view.mode === 'floor' && view.selectedRoomId) {
      setView({ mode: 'floor', floorId: view.floorId, selectedRoomId: null })
    } else {
      setView({ mode: 'building' })
    }
  }

  const backLabel =
    view.mode === 'interior' ? '층 도면' : view.mode === 'floor' ? '전체 건물' : ''

  const headerTitle =
    view.mode === 'building'
      ? '서울시 마포구 합정동 412 — 5층 주거용 복합건물'
      : activeFloor
        ? `${activeFloor.label} · ${activeFloor.name}`
        : ''

  return (
    <div className="flex h-screen min-h-[720px] w-full flex-col overflow-hidden bg-[#090D18]">
      <TopBar
        time={time}
        incidentDuration={incidentDuration}
        activeSensors={activeSensors}
        onBack={view.mode !== 'building' ? handleBack : undefined}
        backLabel={backLabel}
        title={headerTitle}
      />

      <div className="flex flex-1 overflow-hidden">
        <div className="relative flex flex-1 overflow-hidden bg-[#090D18]">
          {view.mode === 'building' && (
            <BuildingOverview
              floors={FLOORS}
              onFloorSelect={handleOpenFloor}
              onRoomSelect={handleSelectRoomFromOverview}
            />
          )}
          {view.mode === 'floor' && activeFloor && (
            <div className="relative flex flex-1 flex-col overflow-hidden">
              <div className="flex-1 overflow-hidden p-2">
                <FloorPlan
                  floor={activeFloor}
                  onSelect={handleSelectRoomFromFloor}
                  selected={selectedRoom}
                />
              </div>
              <FloorPlanLegend />
            </div>
          )}
          {view.mode === 'interior' && activeFloor && selectedRoom && (
            <RoomInterior room={selectedRoom} floor={activeFloor} />
          )}
        </div>

        {view.mode !== 'interior' && (
          <div className="flex w-[300px] flex-shrink-0 flex-col border-l border-[#1A2438] bg-[#0C1220]">
            {selectedRoom && view.mode === 'floor' ? (
              <RoomDetailPanel
                room={selectedRoom}
                floorLabel={activeFloor ? `${activeFloor.label} · ${activeFloor.name}` : ''}
                dispatched={dispatched}
                onDispatch={handleDispatch}
                onBack={() =>
                  setView({
                    mode: 'floor',
                    floorId: (view as { floorId: number }).floorId,
                    selectedRoomId: null,
                  })
                }
                onOpenInterior={handleOpenInterior}
              />
            ) : (
              <PriorityPanel
                floors={FLOORS}
                onSelect={handleSelectFromPriority}
                dispatched={dispatched}
                onDispatch={handleDispatch}
              />
            )}
          </div>
        )}
      </div>

      <AlertTicker items={TICKER} />

      {toast && (
        <div
          className="anim-fade-in pointer-events-none fixed left-1/2 top-16 flex -translate-x-1/2 items-center gap-2 rounded-md border px-5 py-2.5 text-[12px] font-semibold"
          style={{
            background: '#1A3A28',
            borderColor: 'rgba(77,208,160,.3)',
            color: '#4DD0A0',
            zIndex: 100,
          }}
        >
          ✓ {toast}
        </div>
      )}
    </div>
  )
}
