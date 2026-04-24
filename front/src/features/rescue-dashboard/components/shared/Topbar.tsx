import { useNow } from '../../hooks/useNow'
import { useDashboardStore } from '../../stores/dashboardStore'
import { useBuilding } from '../../hooks/useBuilding'

export function Topbar() {
  const view = useDashboardStore((s) => s.view)
  const goBack = useDashboardStore((s) => s.goBack)
  const goToBuilding = useDashboardStore((s) => s.goToBuilding)
  const selectFloor = useDashboardStore((s) => s.selectFloor)
  const now = useNow()
  const building = useBuilding()

  const activeFloorId = view.mode !== 'building' ? view.floorId : null
  const floors = [...building.floors].sort((a, b) => a.id - b.id)

  const currentFloor =
    activeFloorId != null ? building.floors.find((f) => f.id === activeFloorId) : null
  const currentRoom =
    view.mode === 'room' ? currentFloor?.rooms.find((r) => r.id === view.roomId) : null

  return (
    <div className="flex h-[52px] flex-shrink-0 items-center gap-3 border-b border-border-subtle bg-surface-panel px-4">
      {/* Back button — room mode only */}
      {view.mode === 'room' && (
        <button
          onClick={goBack}
          className="flex h-[24px] flex-shrink-0 items-center rounded border border-border-strong bg-surface-base px-2 text-[12px] font-semibold text-action-secondary transition hover:bg-surface-raised"
        >
          ◀ {currentFloor?.label}
        </button>
      )}

      {/* FIRE badge */}
      <div className="flex-shrink-0 rounded bg-status-fire px-2 py-[3px] text-[10px] font-bold tracking-wide text-white">
        FIRE
      </div>

      {/* Building name / breadcrumb */}
      <div className="flex min-w-0 flex-col justify-center">
        {view.mode === 'room' ? (
          <>
            <span className="truncate text-[13px] font-semibold text-text-primary">
              {building.name} / {currentFloor?.label} / {currentRoom?.name}
            </span>
            <span className="truncate text-[11px] text-text-muted">
              {building.id} · 신고접수 {building.reportedAt}
            </span>
          </>
        ) : (
          <>
            <span className="truncate text-[13px] font-semibold text-text-primary">
              {building.name}
            </span>
            <span className="truncate text-[11px] text-text-muted">
              {building.id} · 신고접수 {building.reportedAt}
            </span>
          </>
        )}
      </div>

      {/* Floor tabs (building + floor mode only) */}
      {view.mode !== 'room' && (
        <div className="flex flex-1 items-center justify-center">
          <div className="flex items-center gap-0.5 rounded-md border border-border-subtle bg-surface-base p-0.5">
            <button
              onClick={goToBuilding}
              className={`rounded px-2 py-1 text-[11px] font-semibold transition ${
                view.mode === 'building'
                  ? 'bg-action-secondary/15 text-action-secondary'
                  : 'text-text-muted hover:text-text-secondary'
              }`}
            >
              전체
            </button>
            {floors.map((f) => {
              const active = activeFloorId === f.id
              return (
                <button
                  key={f.id}
                  onClick={() => selectFloor(f.id)}
                  className={`rounded px-2 py-1 text-[11px] font-semibold transition ${
                    active
                      ? 'bg-action-secondary/15 text-action-secondary'
                      : 'text-text-muted hover:text-text-secondary'
                  }`}
                >
                  {f.label}
                </button>
              )
            })}
          </div>
        </div>
      )}

      {/* Push right section to end in room mode */}
      {view.mode === 'room' && <div className="flex-1" />}

      {/* Team badge */}
      <div
        className="flex-shrink-0 rounded px-2 py-1 text-[11px] font-medium text-status-clear"
        style={{
          background: 'rgba(77,208,160,0.1)',
          border: '1px solid rgba(77,208,160,0.2)',
        }}
      >
        ● 1팀 출동중
      </div>

      {/* Time + LIVE */}
      <div className="flex flex-shrink-0 flex-col items-end">
        <div className="tabular-nums text-[13px] font-semibold text-text-primary">
          {now.toTimeString().slice(0, 8)}
        </div>
        <div className="flex items-center gap-1 text-[10px] font-semibold text-status-clear">
          <span className="blink-dot">●</span>
          <span>LIVE</span>
        </div>
      </div>
    </div>
  )
}
