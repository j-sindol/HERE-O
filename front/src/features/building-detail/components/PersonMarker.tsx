type Props = {
  x: number
  y: number
  label?: string
  confidence?: number
}

export function PersonMarker({ x, y, label, confidence }: Props) {
  const opacity = confidence != null ? Math.max(0.5, confidence) : 1

  return (
    <g transform={`translate(${x}, ${y})`} opacity={opacity}>
      {/* Outer pulse ring */}
      <circle r={10} fill="rgba(246,201,14,0.15)" className="pulse-person" />
      {/* Inner dot */}
      <circle r={5} fill="#F6C90E" />
      {label && (
        <text
          y={-12}
          fontSize={3.5}
          fontWeight={600}
          fill="#F6C90E"
          textAnchor="middle"
          dominantBaseline="middle"
        >
          {label}
        </text>
      )}
    </g>
  )
}
