import type { Room } from '../../types'
import { StatusBadge } from './StatusBadge'
import { StatusDot } from './StatusDot'

type Props = {
  rank: number
  room: Room
  floorLabel: string
  onClick?: () => void
}

const RANK_BG = ['#FF6B00', '#FF4444', '#F6C90E', '#4E88F6', '#4A5568']

export function PriorityCard({ rank, room, floorLabel, onClick }: Props) {
  return (
    <button
      onClick={onClick}
      className="anim-slide-up w-full border-b border-border-subtle px-4 py-3 text-left transition hover:bg-surface-raised-hover"
      style={{ cursor: onClick ? 'pointer' : 'default' }}
    >
      <div className="flex items-start gap-3">
        <div
          className="flex h-6 w-6 flex-shrink-0 items-center justify-center rounded text-[11px] font-bold text-surface-base"
          style={{ background: RANK_BG[Math.min(rank - 1, 4)] }}
        >
          {rank}
        </div>
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <StatusDot status={room.status} />
              <span className="truncate text-[13px] font-bold text-text-primary">
                {floorLabel} · {room.name}
              </span>
            </div>
            <StatusBadge status={room.status} />
          </div>
          {room.note && <p className="text-[11px] text-text-secondary">{room.note}</p>}
          <div className="flex items-center gap-3 text-[10px] text-text-muted">
            {room.occupants > 0 && (
              <span className="font-semibold text-status-person">{room.occupants}명 감지</span>
            )}
            {room.signal > 0 && <span>신호 {room.signal}%</span>}
            {room.signal === 0 && <span className="text-status-unknown">신호 불량</span>}
          </div>
        </div>
      </div>
    </button>
  )
}
