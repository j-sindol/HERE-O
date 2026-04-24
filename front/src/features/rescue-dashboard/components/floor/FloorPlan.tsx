import type { Floor, Room, Status } from '../../types'
import { PersonGlow } from './PersonGlow'

type Props = {
  floor: Floor
  selectedRoomId: string | null
  onSelectRoom: (room: Room) => void
}

const FILL: Record<Status, string> = {
  critical: 'rgba(255,107,0,0.18)',
  person: 'rgba(246,201,14,0.14)',
  fire: 'rgba(255,68,68,0.18)',
  clear: 'rgba(78,208,160,0.04)',
  unknown: 'rgba(60,60,90,0.18)',
}

const STROKE: Record<Status, string> = {
  critical: '#FF6B00',
  person: '#F6C90E',
  fire: '#FF4444',
  clear: '#1A3040',
  unknown: '#2A2A4A',
}

const LABEL_COLOR: Record<Status, string> = {
  critical: '#FF6B00',
  person: '#F6C90E',
  fire: '#FF4444',
  clear: '#4DD0A0',
  unknown: '#4A5568',
}

const STAIR_FILL = 'rgba(10,20,40,0.35)'
const STAIR_STROKE = '#1A2A3C'
const CORRIDOR_FILL = 'rgba(15,35,55,0.28)'
const CORRIDOR_STROKE = '#1E3650'

function pulseClass(status: Status) {
  if (status === 'critical') return 'pulse-critical'
  if (status === 'person') return 'pulse-person'
  if (status === 'fire') return 'pulse-fire'
  return ''
}

function isStairRoom(room: Room) {
  return room.isCorridorOrStair && room.layoutType === 'stair'
}

function isCorridorRoom(room: Room) {
  return room.isCorridorOrStair && room.layoutType !== 'stair'
}

export function FloorPlan({ floor, selectedRoomId, onSelectRoom }: Props) {
  return (
    <svg viewBox="0 60 724 440" className="h-full w-full">
      <defs>
        <filter id="glow-y" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="4" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <filter id="glow-o" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="6" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        {/* Stair diagonal hatch */}
        <pattern
          id="hatch-stair"
          width="8"
          height="8"
          patternUnits="userSpaceOnUse"
          patternTransform="rotate(45)"
        >
          <line x1="0" y1="0" x2="0" y2="8" stroke="#1A2A3C" strokeWidth="2" />
        </pattern>
      </defs>

      {/* Floor label */}
      <text x={18} y={100} fontSize={11} fontWeight={700} fill="#5A6478" letterSpacing="1">
        {floor.label} · {floor.name}
      </text>

      {/* Building outer border */}
      <rect
        x={18}
        y={130}
        width={688}
        height={300}
        fill="none"
        stroke="#1A2D42"
        strokeWidth={1.5}
        rx={2}
      />

      {floor.rooms.map((room) => {
        const selected = room.id === selectedRoomId
        const stair = isStairRoom(room)
        const corridor = isCorridorRoom(room)
        const interactive = !room.isCorridorOrStair

        const fill = stair ? STAIR_FILL : corridor ? CORRIDOR_FILL : FILL[room.status]
        const stroke = stair ? STAIR_STROKE : corridor ? CORRIDOR_STROKE : STROKE[room.status]
        const cx = room.x + room.w / 2
        const cy = room.y + room.h / 2

        return (
          <g
            key={room.id}
            onClick={() => interactive && onSelectRoom(room)}
            style={{ cursor: interactive ? 'pointer' : 'default' }}
          >
            {/* Stair hatching background */}
            {stair && (
              <rect
                x={room.x}
                y={room.y}
                width={room.w}
                height={room.h}
                fill="url(#hatch-stair)"
                opacity={0.4}
              />
            )}

            <rect
              x={room.x}
              y={room.y}
              width={room.w}
              height={room.h}
              fill={stair ? 'none' : fill}
              stroke={stroke}
              strokeWidth={selected ? 2.5 : corridor ? 0.5 : 1}
              strokeDasharray={corridor ? '6 4' : undefined}
              rx={1}
              className={interactive ? pulseClass(room.status) : ''}
            />

            {selected && (
              <rect
                x={room.x - 3}
                y={room.y - 3}
                width={room.w + 6}
                height={room.h + 6}
                fill="none"
                stroke={STROKE[room.status]}
                strokeWidth={1.5}
                rx={2}
                opacity={0.45}
              />
            )}

            {/* Room name label */}
            {interactive && (
              <text
                x={cx}
                y={room.y + 28}
                fontSize={room.w < 120 ? 9 : 11}
                fontWeight={600}
                fill={LABEL_COLOR[room.status]}
                textAnchor="middle"
              >
                {room.name}
              </text>
            )}

            {/* Occupant count */}
            {interactive && room.occupants > 0 && (
              <text
                x={cx}
                y={room.y + 48}
                fontSize={9}
                fontWeight={400}
                fill={LABEL_COLOR[room.status]}
                textAnchor="middle"
              >
                {room.occupants}명 감지
              </text>
            )}

            {/* Stair label */}
            {stair && (
              <text
                x={cx}
                y={cy + 4}
                fontSize={8}
                fontWeight={700}
                fill="#2A4060"
                textAnchor="middle"
                dominantBaseline="middle"
              >
                {room.name}
              </text>
            )}

            {/* Corridor label */}
            {corridor && (
              <text
                x={cx}
                y={cy + 4}
                fontSize={9}
                fontWeight={600}
                fill="#3A6080"
                textAnchor="middle"
                dominantBaseline="middle"
                letterSpacing="2"
              >
                복 도
              </text>
            )}

            {/* Person detection glow */}
            {interactive &&
              (room.status === 'critical' || room.status === 'person') &&
              (room.personProb ?? 0) > 0.1 && (
                <PersonGlow
                  cx={cx}
                  cy={cy + 30}
                  status={room.status}
                  r={Math.min(room.w * 0.18, 28)}
                />
              )}

            {/* Note (only for wide enough rooms) */}
            {interactive && room.note && room.w >= 100 && (
              <text
                x={cx}
                y={room.y + room.h - 12}
                fontSize={8}
                fontWeight={400}
                fill={LABEL_COLOR[room.status]}
                textAnchor="middle"
                opacity={0.7}
              >
                {room.note}
              </text>
            )}
          </g>
        )
      })}
    </svg>
  )
}
