type Props = {
  messages: string[]
}

export function AlertTicker({ messages }: Props) {
  const text = messages.join('  ·  ')
  return (
    <div className="flex h-9 flex-shrink-0 items-center overflow-hidden border-t border-border-subtle bg-surface-panel px-3">
      <span className="mr-3 flex-shrink-0 text-[10px] font-bold text-status-fire">ALERT</span>
      <span className="truncate text-[11px] text-text-muted">{text}</span>
    </div>
  )
}
