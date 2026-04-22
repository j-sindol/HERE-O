type Props = {
  value: number
  size?: number
}

export function SignalBars({ value, size = 3 }: Props) {
  const segs = 5
  const active = value === 0 ? 0 : Math.ceil((value / 100) * segs)
  const color =
    value === 0 ? '#2A2A4A' : value < 40 ? '#FF4444' : value < 70 ? '#F6C90E' : '#4DD0A0'

  return (
    <div className="flex items-end gap-0.5">
      {Array.from({ length: segs }, (_, i) => (
        <div
          key={i}
          className="w-[3px] rounded-[1px]"
          style={{
            height: `${size + i * 2}px`,
            background: i < active ? color : '#1E2D42',
          }}
        />
      ))}
    </div>
  )
}
