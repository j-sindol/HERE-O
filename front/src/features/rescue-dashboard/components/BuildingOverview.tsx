import { STATUS } from '../constants/status'
import type { Floor, Room } from '../types'

type Props = {
  floors: Floor[]
  onFloorSelect: (floorId: number) => void
  onRoomSelect: (floor: Floor, room: Room) => void
}

export function BuildingOverview({ floors, onFloorSelect, onRoomSelect }: Props) {
  return (
    <div className="flex flex-1 flex-col gap-1.5 overflow-y-auto px-5 py-4">
      <div className="mb-1 pl-0.5 font-mono text-[10px] tracking-wider text-[#3A4558]">
        한강로 복합건물 · 전체 {floors.length}개 층 ·{' '}
        <span className="text-[#4E88F6]">층 번호</span> 클릭 → 층 도면 &nbsp;|&nbsp;{' '}
        <span className="text-[#8A9AB8]">호실</span> 클릭 → 호실 도면
      </div>
      {floors.map((floor, idx) => (
        <FloorRow
          key={floor.id}
          floor={floor}
          onRoomSelect={(room) => onRoomSelect(floor, room)}
          onFloorSelect={onFloorSelect}
          delay={idx * 50}
        />
      ))}
    </div>
  )
}

type RowProps = {
  floor: Floor
  onFloorSelect: (id: number) => void
  onRoomSelect: (room: Room) => void
  delay: number
}

function FloorRow({ floor, onFloorSelect, onRoomSelect, delay }: RowProps) {
  const tiledRooms = floor.rooms.filter((r) => r.rowW > 0)
  const totalW = tiledRooms.reduce((s, r) => s + r.rowW, 0)
  const hasFire = floor.rooms.some((r) => r.status === 'fire' || r.status === 'critical')
  const hasPerson = floor.rooms.some((r) => r.status === 'person' || r.status === 'critical')
  const accentColor = hasFire ? '#FF4444' : hasPerson ? '#F6C90E' : '#1E2D42'
  const floorOcc = floor.rooms.reduce((s, r) => s + (r.occupants || 0), 0)

  return (
    <div
      className="anim-slide-up flex overflow-hidden rounded border"
      style={{
        borderColor: `${accentColor}55`,
        animationDelay: `${delay}ms`,
      }}
    >
      <button
        onClick={() => onFloorSelect(floor.id)}
        className="group flex w-[68px] flex-shrink-0 cursor-pointer flex-col items-center justify-center border-r border-[#1A2438] bg-[#0C1220] py-2.5 transition hover:bg-[#141E30]"
        style={{
          borderLeft: `3px solid ${accentColor}`,
        }}
      >
        <span className="font-sans text-lg font-bold tracking-widest text-[#E8EDF5] transition group-hover:text-[#4E88F6]">
          {floor.label}
        </span>
        <span className="mt-0.5 px-1 text-center font-mono text-[9px] leading-tight text-[#5A6478] transition group-hover:text-[#4E88F6]">
          {floor.name}
        </span>
        {floorOcc > 0 && (
          <div className="mt-1.5 flex items-center gap-1">
            <div className="blink-dot h-1.5 w-1.5 rounded-full bg-[#F6C90E]" />
            <span className="font-mono text-[9px] font-bold text-[#F6C90E]">{floorOcc}</span>
          </div>
        )}
        <span className="mt-1 font-mono text-[8px] text-[#4E88F6] opacity-0 transition group-hover:opacity-80">
          도면 ▶
        </span>
      </button>
      <div className="flex flex-1">
        {tiledRooms.map((room, i) => (
          <RoomTile
            key={room.id}
            room={room}
            flex={room.rowW / totalW}
            onSelect={() => onRoomSelect(room)}
            delay={i * 30}
          />
        ))}
      </div>
    </div>
  )
}

function RoomTile({
  room,
  flex,
  onSelect,
  delay,
}: {
  room: Room
  flex: number
  onSelect: () => void
  delay: number
}) {
  const s = STATUS[room.status]
  const isRoom = room.type === 'room'
  return (
    <button
      onClick={isRoom ? onSelect : undefined}
      className="anim-slide-up relative flex min-w-0 flex-col items-start gap-1 overflow-hidden border-l border-[#1A2438] px-2.5 py-3 text-left transition"
      style={{
        flex,
        cursor: isRoom ? 'pointer' : 'default',
        background: s.bg,
        borderTop: `2px solid ${s.stroke}`,
        animationDelay: `${delay}ms`,
      }}
      onMouseEnter={(e) => {
        if (!isRoom) return
        e.currentTarget.style.background = s.bg.replace(
          /[\d.]+\)$/,
          (m) => String(Math.min(parseFloat(m) * 2, 0.28)) + ')',
        )
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.background = s.bg
      }}
    >
      <div className="flex w-full items-center gap-1.5">
        <div
          className={`h-1.5 w-1.5 flex-shrink-0 rounded-full ${room.status === 'fire' || room.status === 'critical' ? 'blink-dot' : ''}`}
          style={{ background: s.color }}
        />
        <span className="flex-1 truncate text-left text-[13px] font-bold text-[#E8EDF5]">
          {room.name}
        </span>
      </div>
      <span
        className="block w-full truncate text-left font-mono text-[9px] tracking-wide"
        style={{ color: s.color }}
      >
        {s.label}
      </span>
      {(room.occupants ?? 0) > 0 && (
        <div
          className="flex items-center gap-1 px-1.5 py-0.5"
          style={{
            background: 'rgba(246,201,14,0.12)',
            border: '1px solid rgba(246,201,14,0.4)',
          }}
        >
          <svg width="7" height="10" viewBox="0 0 10 14">
            <circle cx="5" cy="3" r="2.5" fill="#F6C90E" />
            <path d="M1 13 Q1 7.5 5 7.5 Q9 7.5 9 13" fill="#F6C90E" />
          </svg>
          <span className="font-mono text-[9px] font-bold text-[#F6C90E]">
            {room.occupants}명
          </span>
        </div>
      )}
    </button>
  )
}
