type Props = {
  /** canvas width in meters — badge anchored to top-right corner */
  canvasWidth: number
  tmp: number
}

function tempColor(tmp: number): string {
  if (tmp >= 80) return '#FF4444'
  if (tmp >= 60) return '#FF6B00'
  if (tmp >= 40) return '#F6C90E'
  return '#4DD0A0'
}

export function TempBadge({ canvasWidth, tmp }: Props) {
  const color = tempColor(tmp)
  const label = `${tmp.toFixed(1)}°C`
  const x = canvasWidth - 1

  return (
    <g transform={`translate(${x}, 1)`}>
      <rect x={-9} y={0} width={9} height={4.5} rx={0.8} fill="rgba(0,0,0,0.55)" />
      <text
        x={-4.5}
        y={3.2}
        fontSize={2.8}
        fontWeight={700}
        fill={color}
        textAnchor="middle"
        dominantBaseline="middle"
      >
        {label}
      </text>
    </g>
  )
}
