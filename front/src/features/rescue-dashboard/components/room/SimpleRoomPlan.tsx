import type { Room, Status } from '../../types'

type Props = {
  room: Room
}

const STATUS_COLORS: Record<Status, { fill: string; stroke: string; text: string }> = {
  critical: { fill: 'rgba(255,107,0,0.12)', stroke: '#FF6B00', text: '#FF6B00' },
  person: { fill: 'rgba(246,201,14,0.10)', stroke: '#F6C90E', text: '#F6C90E' },
  fire: { fill: 'rgba(255,68,68,0.15)', stroke: '#FF4444', text: '#FF4444' },
  clear: { fill: 'rgba(78,208,160,0.05)', stroke: '#4DD0A0', text: '#4DD0A0' },
  unknown: { fill: 'rgba(60,60,90,0.15)', stroke: '#2A2A4A', text: '#5A6478' },
}

const STATUS_LABEL: Record<Status, string> = {
  critical: 'CRITICAL',
  person: 'PERSON',
  fire: 'FIRE',
  clear: 'CLEAR',
  unknown: 'UNKNOWN',
}

export function SimpleRoomPlan({ room }: Props) {
  const c = STATUS_COLORS[room.status]
  const RX = 80
  const RY = 60
  const RW = 500
  const RH = 300

  return (
    <svg viewBox="0 0 660 420" className="h-full w-full">
      {/* Overlay label */}
      <text x={RX} y={RY - 14} fontSize={9} fontWeight={600} fill="#2A405A">
        호실 도면 · {room.name} · CSI 커버리지 {room.signal}%
      </text>

      {/* Room rectangle */}
      <rect
        x={RX}
        y={RY}
        width={RW}
        height={RH}
        fill={c.fill}
        stroke={c.stroke}
        strokeWidth={2}
        rx={4}
      />

      {/* Room name */}
      <text
        x={RX + RW / 2}
        y={RY + RH / 2 - 18}
        fontSize={28}
        fontWeight={700}
        fill={c.text}
        textAnchor="middle"
        dominantBaseline="middle"
      >
        {room.name}
      </text>

      {/* Status badge */}
      <text
        x={RX + RW / 2}
        y={RY + RH / 2 + 20}
        fontSize={12}
        fontWeight={700}
        fill={c.text}
        textAnchor="middle"
        dominantBaseline="middle"
        opacity={0.7}
      >
        ● {STATUS_LABEL[room.status]}
      </text>

      {/* Occupant count */}
      {room.occupants > 0 && (
        <text
          x={RX + RW / 2}
          y={RY + RH / 2 + 52}
          fontSize={11}
          fontWeight={400}
          fill={c.text}
          textAnchor="middle"
          dominantBaseline="middle"
          opacity={0.6}
        >
          {room.occupants}명 감지
        </text>
      )}
    </svg>
  )
}
