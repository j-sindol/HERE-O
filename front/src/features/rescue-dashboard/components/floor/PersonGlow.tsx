import type { Status } from '../../types'

type Props = {
  cx: number
  cy: number
  status: Status
  r?: number
}

const GLOW_COLOR: Partial<Record<Status, string>> = {
  critical: '#FF6B00',
  person: '#F6C90E',
}

export function PersonGlow({ cx, cy, status, r = 20 }: Props) {
  const color = GLOW_COLOR[status] ?? '#F6C90E'
  const pulseClass = status === 'critical' ? 'pulse-critical' : 'pulse-person'

  return (
    <g className={pulseClass}>
      {/* Outer ring */}
      <circle
        cx={cx}
        cy={cy}
        r={r * 2}
        fill={`${color}10`}
        stroke={`${color}25`}
        strokeWidth={0.5}
      />
      {/* Middle ring */}
      <circle
        cx={cx}
        cy={cy}
        r={r * 1.35}
        fill={`${color}18`}
        stroke={`${color}55`}
        strokeWidth={0.8}
      />
      {/* Inner dot */}
      <circle cx={cx} cy={cy} r={r * 0.38} fill={color} />
    </g>
  )
}
