import type { Room, Status } from '../../types'
import { DEFAULT_ZONE_COLOR, ROOM_LAYOUTS, ZONE_COLORS } from '../../data/layouts'

type Props = {
  room: Room
}

const STATUS_BORDER: Record<Status, string> = {
  critical: '#FF6B00',
  person: '#F6C90E',
  fire: '#FF4444',
  clear: '#4DD0A0',
  unknown: '#2A3A55',
}

const STATUS_GLOW_COLOR: Record<Status, { fill: string; stroke: string }> = {
  person: { fill: 'rgba(246,201,14,0.22)', stroke: '#F6C90E' },
  critical: { fill: 'rgba(255,107,0,0.22)', stroke: '#FF6B00' },
  fire: { fill: 'rgba(255,68,68,0.22)', stroke: '#FF4444' },
  clear: { fill: 'rgba(78,208,160,0.12)', stroke: '#4DD0A0' },
  unknown: { fill: 'rgba(60,60,90,0.12)', stroke: '#3A5070' },
}

const VW = 700
const VH = 460
const PAD_X = 40
const PAD_Y = 50

export function UnitFloorPlan({ room }: Props) {
  const layout = room.layoutType ? ROOM_LAYOUTS[room.layoutType] : null
  if (!layout) return null

  const W = VW - PAD_X * 2 // 620
  const H = VH - PAD_Y * 2 // 360
  const cellW = W / layout.cols
  const cellH = H / layout.rows
  const accentColor = STATUS_BORDER[room.status]
  const glowColors = STATUS_GLOW_COLOR[room.status]

  return (
    <svg viewBox={`0 0 ${VW} ${VH}`} className="h-full w-full">
      <defs>
        <filter id="unit-glow" x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="10" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <filter id="badge-shadow" x="-10%" y="-10%" width="120%" height="120%">
          <feDropShadow dx="0" dy="1" stdDeviation="3" floodColor="rgba(0,0,0,0.6)" />
        </filter>
      </defs>

      {/* Room outline */}
      <rect
        x={PAD_X}
        y={PAD_Y}
        width={W}
        height={H}
        fill="rgba(8,16,30,0.6)"
        stroke={accentColor}
        strokeWidth={2}
        rx={3}
      />

      {/* Header label */}
      <text x={PAD_X} y={PAD_Y - 14} fontSize={9} fontWeight={600} fill="#4A6A8A" letterSpacing="1">
        호실 도면 · {room.name} · {room.layoutType?.replace('_', ' ').toUpperCase()}
      </text>

      {/* Interior zones */}
      {layout.zones.map((zone) => {
        const zx = PAD_X + zone.x * cellW
        const zy = PAD_Y + zone.y * cellH
        const zw = zone.w * cellW
        const zh = zone.h * cellH
        const color = ZONE_COLORS[zone.name] ?? ZONE_COLORS[zone.id] ?? DEFAULT_ZONE_COLOR

        return (
          <g key={zone.id}>
            <rect
              x={zx}
              y={zy}
              width={zw}
              height={zh}
              fill={color.fill}
              stroke={color.stroke}
              strokeWidth={1}
              rx={1}
            />
            {/* Zone name */}
            <text
              x={zx + zw / 2}
              y={zy + zh / 2 - (zh > 60 ? 6 : 0)}
              fontSize={zw < 80 || zh < 50 ? 8 : 10}
              fontWeight={600}
              fill={color.text}
              textAnchor="middle"
              dominantBaseline="middle"
            >
              {zone.name}
            </text>
            {/* Dimension hint for large-enough zones */}
            {zw >= 100 && zh >= 70 && (
              <text
                x={zx + zw / 2}
                y={zy + zh / 2 + 12}
                fontSize={8}
                fontWeight={400}
                fill={color.text}
                textAnchor="middle"
                dominantBaseline="middle"
                opacity={0.5}
              >
                {zone.w}×{zone.h}칸
              </text>
            )}
          </g>
        )
      })}

      {/* Occupant detection zones */}
      {room.zones?.map((oz) => {
        const ox = PAD_X + oz.cx * W
        const oy = PAD_Y + oz.cy * H
        const baseR = oz.r * Math.min(W, H)

        return (
          <g key={oz.id} className="pulse-person">
            {/* Concentric rings */}
            <circle
              cx={ox}
              cy={oy}
              r={baseR * 2.2}
              fill={glowColors.fill.replace('0.22', '0.05')}
              stroke={glowColors.stroke}
              strokeWidth={0.8}
              opacity={0.5}
            />
            <circle
              cx={ox}
              cy={oy}
              r={baseR * 1.5}
              fill={glowColors.fill.replace('0.22', '0.1')}
              stroke={glowColors.stroke}
              strokeWidth={1}
              opacity={0.7}
            />
            <circle
              cx={ox}
              cy={oy}
              r={baseR}
              fill={glowColors.fill}
              stroke={glowColors.stroke}
              strokeWidth={1.5}
              filter="url(#unit-glow)"
            />
            {/* Center dot */}
            <circle cx={ox} cy={oy} r={baseR * 0.35} fill={glowColors.stroke} opacity={0.9} />

            {/* Count badge */}
            <rect
              x={ox + baseR + 6}
              y={oy - 18}
              width={58}
              height={36}
              rx={3}
              fill="rgba(8,20,40,0.95)"
              stroke={glowColors.stroke}
              strokeWidth={1.2}
              filter="url(#badge-shadow)"
            />
            <text
              x={ox + baseR + 6 + 29}
              y={oy - 2}
              fontSize={14}
              fontWeight={700}
              fill={glowColors.stroke}
              textAnchor="middle"
            >
              {oz.count}명
            </text>
            <text
              x={ox + baseR + 6 + 29}
              y={oy + 13}
              fontSize={9}
              fontWeight={400}
              fill={glowColors.stroke}
              textAnchor="middle"
              opacity={0.7}
            >
              {Math.round(oz.confidence * 100)}%
            </text>

            {/* Zone name tag */}
            {oz.zoneName && (
              <text
                x={ox}
                y={oy - baseR - 6}
                fontSize={8}
                fontWeight={600}
                fill={glowColors.stroke}
                textAnchor="middle"
                opacity={0.8}
              >
                {oz.zoneName}
              </text>
            )}
          </g>
        )
      })}
    </svg>
  )
}
