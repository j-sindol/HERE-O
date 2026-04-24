import { useEffect } from 'react'
import { useDashboardStore } from './stores/dashboardStore'
import { Topbar } from './components/shared/Topbar'
import { BuildingView } from './components/building/BuildingView'
import { FloorView } from './components/floor/FloorView'
import { RoomDetailView } from './components/room/RoomDetailView'

export function RescueDashboard() {
  const mode = useDashboardStore((s) => s.view.mode)
  const status = useDashboardStore((s) => s.status)
  const error = useDashboardStore((s) => s.error)
  const loadBuilding = useDashboardStore((s) => s.loadBuilding)

  useEffect(() => {
    loadBuilding()
  }, [loadBuilding])

  if (status === 'idle' || status === 'loading') {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-surface-base">
        <div className="flex flex-col items-center gap-3">
          <div className="h-6 w-6 animate-spin rounded-full border-2 border-t-transparent border-action-secondary" />
          <span className="text-[12px] text-text-muted">데이터 로드 중…</span>
        </div>
      </div>
    )
  }

  if (status === 'error') {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-surface-base">
        <div className="flex flex-col items-center gap-3 text-center">
          <span className="text-[14px] font-bold text-status-fire">데이터 로드 실패</span>
          <span className="text-[12px] text-text-muted">{error}</span>
          <button
            onClick={() => loadBuilding()}
            className="mt-1 rounded border border-action-secondary px-4 py-2 text-[12px] text-action-secondary transition hover:bg-surface-raised"
          >
            재시도
          </button>
        </div>
      </div>
    )
  }

  return (
    <div
      className="flex h-screen w-full flex-col overflow-hidden bg-surface-base"
      style={{ minWidth: 1024, minHeight: 768 }}
    >
      <Topbar />
      <div className="flex flex-1 overflow-hidden anim-fade-in">
        {mode === 'building' && <BuildingView />}
        {mode === 'floor' && <FloorView />}
        {mode === 'room' && <RoomDetailView />}
      </div>
    </div>
  )
}
