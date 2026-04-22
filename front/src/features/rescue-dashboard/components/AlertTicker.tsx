import type { TickerItem } from '../types'

type Props = {
  items: TickerItem[]
}

const TAG_COLOR: Record<TickerItem['tag'], string> = {
  ALERT: '#FF4444',
  WARNING: '#FF6B00',
  INFO: '#4DD0A0',
  UPDATE: '#4E88F6',
}

export function AlertTicker({ items }: Props) {
  const doubled = [...items, ...items]
  return (
    <div className="relative flex h-9 flex-shrink-0 items-center overflow-hidden border-t border-[#1A2438] bg-[#0A0F1C]">
      <div className="flex h-full flex-shrink-0 items-center whitespace-nowrap border-r border-[#1A2438] px-3.5 text-[10px] font-bold tracking-[0.1em] text-[#FF4444]">
        LIVE
      </div>
      <div className="relative flex-1 overflow-hidden">
        <div
          className="flex gap-12 whitespace-nowrap"
          style={{ animation: 'tickerScroll 38s linear infinite' }}
        >
          {doubled.map((item, i) => (
            <span
              key={i}
              className="whitespace-nowrap font-mono text-[11px] text-[#8A9AB8]"
            >
              <span style={{ color: TAG_COLOR[item.tag], fontWeight: 700 }}>[{item.tag}]</span>{' '}
              {item.msg}
            </span>
          ))}
        </div>
      </div>
    </div>
  )
}
