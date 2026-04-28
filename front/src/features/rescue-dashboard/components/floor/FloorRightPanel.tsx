import type { Floor, Room, Status } from '../../types'
import { useDashboardStore } from '../../stores/dashboardStore'

type Props = {
  floor: Floor
}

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

function SignalBars({ signal, accent }: { signal: number; accent: string }) {
  const active =
    signal <= 0 ? 0 : signal >= 85 ? 5 : signal >= 70 ? 4 : signal >= 50 ? 3 : signal >= 30 ? 2 : 1
  const heights = [6, 8, 10, 12, 14]
  return (
    <div className="flex items-end gap-[2px]">
      {heights.map((h, i) => (
        <div
          key={i}
          className="w-[4px] rounded-[1px]"
          style={{
            height: h,
            background: i < active ? accent : '#2a2e3c',
          }}
        />
      ))}
    </div>
  )
}

export function FloorRightPanel({ floor }: Props) {
  const dispatch = useDashboardStore((s) => s.dispatch)
  const openRoomDetail = useDashboardStore((s) => s.openRoomDetail)
  const selectRoom = useDashboardStore((s) => s.selectRoom)
  const dispatched = useDashboardStore((s) => s.dispatched)

  const priorityRooms = floor.rooms
    .filter(
      (r) =>
        !r.isCorridorOrStair &&
        (r.status === 'critical' || r.status === 'person' || r.status === 'fire'),
    )
    .sort((a, b) => {
      const o = STATUS_ORDER[a.status] - STATUS_ORDER[b.status]
      if (o !== 0) return o
      return (b.personProb ?? 0) - (a.personProb ?? 0)
    })

  const signalLostRooms = floor.rooms.filter(
    (r) => !r.isCorridorOrStair && (r.signal === 0 || r.status === 'unknown'),
  )

  const totalOccupants = floor.rooms.reduce((s, r) => s + r.occupants, 0)
  const dangerCount = priorityRooms.length

  return (
    <div className="flex w-[300px] flex-shrink-0 flex-col border-l border-border-subtle bg-surface-panel">
      {/* Header */}
      <div className="flex flex-col justify-center border-b border-border-subtle px-4 py-3">
        <h2 className="text-[10px] font-bold uppercase tracking-widest text-text-muted">
          구조 우선순위
        </h2>
        <p className="mt-0.5 text-[11px] font-semibold text-status-critical">
          위험 {dangerCount}건 · 요구조자 {totalOccupants}명
        </p>
      </div>

      {/* Priority cards */}
      <div className="flex-1 overflow-y-auto scrollbar-thin px-3 py-3 space-y-2">
        {priorityRooms.map((room, idx) => (
          <PriorityRoomCard
            key={room.id}
            room={room}
            rank={idx + 1}
            isDispatched={dispatched.has(room.id)}
            onSelect={() => selectRoom(room.id)}
            onDetail={() => openRoomDetail(room.id)}
            onDispatch={() => dispatch(room.id)}
          />
        ))}

        {/* Signal-lost summary */}
        {signalLostRooms.length > 0 && (
          <div className="border-t border-border-subtle pt-3">
            <p className="mb-2 text-[10px] font-bold text-text-muted">
              ⚠ 신호 끊김 ({signalLostRooms.length})
            </p>
            <div className="flex flex-wrap gap-1.5">
              {signalLostRooms.map((r) => (
                <button
                  key={r.id}
                  onClick={() => selectRoom(r.id)}
                  className="rounded border border-border-strong bg-surface-raised px-3 py-1 text-[11px] font-semibold text-text-secondary transition hover:brightness-125"
                >
                  {r.name}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

function PriorityRoomCard({
  room,
  rank,
  isDispatched,
  onSelect,
  onDetail,
  onDispatch,
}: {
  room: Room
  rank: number
  isDispatched: boolean
  onSelect: () => void
  onDetail: () => void
  onDispatch: () => void
}) {
  const accent = ACCENT[room.status]
  return (
    <div
      onClick={onSelect}
      className="anim-slide-up relative overflow-hidden rounded-md bg-surface-raised transition hover:brightness-125"
    >
      <div className="absolute left-0 top-0 h-full w-[3px]" style={{ background: accent }} />
      <div className="flex flex-col gap-1.5 px-3 py-3 pl-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-bold" style={{ color: accent }}>
              #{rank}
            </span>
            <span className="text-[14px] font-semibold text-text-primary">{room.name}</span>
          </div>
          <span className="text-[10px] font-bold tracking-wide" style={{ color: accent }}>
            ● {STATUS_LABEL[room.status]}
          </span>
        </div>
        {room.note && <p className="text-[11px] text-text-secondary">{room.note}</p>}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-1.5">
            <span className="text-[10px] text-text-muted">신호</span>
            <SignalBars signal={room.signal} accent={accent} />
          </div>
          <div className="flex gap-1.5">
            <button
              onClick={(e) => {
                e.stopPropagation()
                onDetail()
              }}
              className="rounded px-2 py-1 text-[10px] font-semibold text-action-secondary"
              style={{
                background: '#1a2d4a',
                border: '1px solid rgba(78,136,246,0.4)',
              }}
            >
              상세
            </button>
            <button
              onClick={(e) => {
                e.stopPropagation()
                if (!isDispatched) onDispatch()
              }}
              disabled={isDispatched}
              className="rounded bg-action-primary px-3 py-1 text-[11px] font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
            >
              {isDispatched ? '✓ 출동됨' : '출동 지시'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
