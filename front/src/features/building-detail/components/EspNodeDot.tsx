type Props = {
  x: number
  y: number
  espNum?: number
}

export function EspNodeDot({ x, y, espNum }: Props) {
  return (
    <g transform={`translate(${x}, ${y})`}>
      <title>{espNum !== undefined ? `wifi 단말 #${espNum}` : 'wifi 단말'}</title>
      <circle r={2.5} fill="#4E88F6" opacity={0.9} />
      <circle r={4.5} fill="none" stroke="#4E88F6" strokeWidth={0.8} opacity={0.4} />
    </g>
  )
}
