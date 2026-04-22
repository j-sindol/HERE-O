import { STATUS } from '../constants/status'
import type { Room } from '../types'

type Props = {
  room: Room
}

export function PersonZoneDetail({ room }: Props) {
  const s = STATUS[room.status]
  const zones =
    (room.personCount ?? 0) >= 2
      ? [
          { cx: 55, cy: 55, rx: 28, ry: 20, op: 0.7 },
          { cx: 100, cy: 65, rx: 22, ry: 16, op: 0.45 },
        ]
      : [{ cx: 78, cy: 58, rx: 30, ry: 22, op: 0.7 }]

  return (
    <svg
      className="mb-2 w-full rounded-md border border-[#1A2438] bg-[#0A0F1C]"
      viewBox="0 0 156 100"
    >
      <rect width="156" height="100" fill="#0A0F1C" />
      <rect
        x="4"
        y="4"
        width="148"
        height="92"
        fill="none"
        stroke="#1A2D42"
        strokeWidth="1"
        rx="2"
      />
      {zones.map((z, i) => (
        <g key={i}>
          <ellipse
            cx={z.cx}
            cy={z.cy}
            rx={z.rx * 1.8}
            ry={z.ry * 1.8}
            fill={`${s.color}08`}
            stroke={`${s.color}20`}
            strokeWidth="0.5"
          />
          <ellipse
            cx={z.cx}
            cy={z.cy}
            rx={z.rx}
            ry={z.ry}
            fill={`${s.color}18`}
            stroke={s.color}
            strokeWidth="0.8"
            strokeDasharray="3,2"
            opacity={z.op}
          />
          <circle cx={z.cx} cy={z.cy} r="5" fill={s.color} opacity="0.9" />
          <circle cx={z.cx} cy={z.cy - 5} r="3.5" fill={s.color} opacity="0.9" />
        </g>
      ))}
      <path
        d="M 148 40 Q 130 40 130 58"
        fill="none"
        stroke="#1A2D42"
        strokeWidth="1"
        strokeDasharray="2,2"
      />
      <text x="8" y="90" fontSize="7" fill="#2A3A52" fontFamily="JetBrains Mono, monospace">
        추정 위치 영역 (확률 기반)
      </text>
    </svg>
  )
}
