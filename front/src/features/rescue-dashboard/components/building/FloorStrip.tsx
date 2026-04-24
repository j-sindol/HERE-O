import type { Floor, Status, StripRoom } from '../../types'

type Props = {
  floor: Floor
  onSelect: () => void
  onRoomSelect?: (roomId: string) => void
}

const TINT_BG: Record<Status, string> = {
  critical: 'rgba(255,107,0,0.12)',
  person: 'rgba(246,201,14,0.1)',
  fire: 'rgba(255,68,68,0.15)',
  clear: 'rgba(78,208,160,0.05)',
  unknown: 'rgba(30,40,56,0.4)',
}

const TINT_BORDER: Record<Status, string> = {
  critical: 'rgba(255,107,0,0.5)',
  person: 'rgba(246,201,14,0.4)',
  fire: 'rgba(255,68,68,0.6)',
  clear: '#2a405a',
  unknown: '#2a405a',
}

const LABEL_COLOR: Record<Status, string> = {
  critical: 'text-status-critical',
  person: 'text-status-person',
  fire: 'text-status-fire',
  clear: 'text-status-clear',
  unknown: 'text-text-muted',
}

const DIVIDER_COLOR: Record<Status, string> = {
  critical: 'rgba(255,107,0,0.4)',
  person: 'rgba(246,201,14,0.3)',
  fire: 'rgba(255,68,68,0.4)',
  clear: '#2a405a',
  unknown: '#2a405a',
}

function roomLabelClass(room: StripRoom, floorStatus: Status): string {
  if (room.isStair) return 'text-text-muted'
  if (room.status === 'clear' && floorStatus !== 'unknown') return 'text-status-clear'
  if (room.status === 'unknown') return 'text-text-muted'
  return LABEL_COLOR[room.status]
}

export function FloorStrip({ floor, onSelect, onRoomSelect }: Props) {
  return (
    <div
      role="button"
      tabIndex={0}
      onClick={onSelect}
      onKeyDown={(e) => e.key === 'Enter' && onSelect()}
      className="group flex h-full w-full cursor-pointer items-stretch transition hover:brightness-125"
      style={{
        background: TINT_BG[floor.status],
        border: `1px solid ${TINT_BORDER[floor.status]}`,
      }}
    >
      {floor.stripRooms.map((room, idx) => (
        <div
          key={room.id}
          className="relative flex items-center justify-center"
          style={{
            flex: `${room.width} ${room.width} 0`,
            borderRight:
              idx < floor.stripRooms.length - 1
                ? `1px solid ${DIVIDER_COLOR[floor.status]}`
                : undefined,
          }}
          onClick={(e) => {
            if (!room.isStair && onRoomSelect) {
              e.stopPropagation()
              onRoomSelect(room.id)
            }
          }}
        >
          <div className="flex flex-col items-center gap-[1px]">
            <span
              className={`text-[9px] ${room.isStair ? 'font-semibold' : room.subLabel ? 'font-semibold' : 'font-normal'} ${roomLabelClass(room, floor.status)}`}
            >
              {room.label}
            </span>
            {room.subLabel && (
              <span className={`text-[8px] font-semibold ${roomLabelClass(room, floor.status)}`}>
                {room.subLabel}
              </span>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}
