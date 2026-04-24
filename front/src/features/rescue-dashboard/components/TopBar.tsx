type Props = {
  time: Date
  incidentDuration: string
  activeSensors: number
  onBack?: () => void
  backLabel?: string
  title: string
  subtitle?: string
}

export function TopBar({
  time,
  incidentDuration,
  activeSensors,
  onBack,
  backLabel,
  title,
  subtitle,
}: Props) {
  return (
    <div className="flex h-[52px] flex-shrink-0 items-center gap-4 border-b border-[#1A2438] bg-[#0C1220] px-4">
      {onBack && (
        <button
          onClick={onBack}
          className="cursor-pointer rounded border border-[#2A4060] bg-[#1A2D4A] px-3 py-1 text-xs font-semibold text-[#4E88F6] transition hover:bg-[#203854]"
        >
          ◀ {backLabel || '뒤로'}
        </button>
      )}
      <div className="rounded bg-[#FF4444] px-2 py-[3px] text-[10px] font-bold tracking-[0.08em] text-white">
        화재
      </div>
      <div className="flex flex-1 items-center gap-3 overflow-hidden">
        <div className="truncate text-[13px] font-semibold text-[#E8EDF5]">{title}</div>
        {subtitle && (
          <div className="truncate font-mono text-[11px] text-[#5A6478]">{subtitle}</div>
        )}
        <div className="font-mono text-[11px] text-[#5A6478]">
          신고 접수 09:14 · 경과 {incidentDuration} · CSI 센서 {activeSensors}개 활성
        </div>
      </div>
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-1.5 rounded border border-[#4DD0A033] bg-[#4DD0A01a] px-2.5 py-1 text-[11px] font-medium text-[#4DD0A0]">
          <div className="blink-dot h-1.5 w-1.5 rounded-full bg-[#FF4444]" />팀 1 활동 중
        </div>
        <div className="font-mono text-[13px] font-semibold text-[#E8EDF5]">
          {time.toTimeString().slice(0, 8)}
        </div>
      </div>
    </div>
  )
}
