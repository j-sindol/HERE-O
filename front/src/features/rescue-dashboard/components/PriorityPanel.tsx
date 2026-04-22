import { STATUS } from '../constants/status'
import type { Floor, Room } from '../types'
import { SignalBars } from './SignalBars'

type Props = {
  floors: Floor[]
  onSelect: (floor: Floor, room: Room) => void
  dispatched: string[]
  onDispatch: (roomId: string) => void
}

export function PriorityPanel({ floors, onSelect, dispatched, onDispatch }: Props) {
  const priorities: Array<{ floor: Floor; room: Room }> = []
  floors.forEach((f) => {
    f.rooms.forEach((r) => {
      if (r.priority) priorities.push({ floor: f, room: r })
    })
  })
  priorities.sort((a, b) => (a.room.priority || 99) - (b.room.priority || 99))

  const signalLost = floors.flatMap((f) => f.signalLost)

  return (
    <>
      <div className="border-b border-[#1A2438] px-4 pb-2.5 pt-3.5">
        <div className="text-[11px] font-bold uppercase tracking-[0.1em] text-[#4A5568]">
          구조 우선순위
        </div>
        <div className="mt-0.5 text-[11px] font-semibold text-[#FF6B00]">
          {priorities.length}개 구역 요구조자 감지됨
        </div>
      </div>
      <div className="scrollbar-thin flex-1 overflow-y-auto p-2">
        {priorities.map(({ floor, room }) => {
          const s = STATUS[room.status]
          const isDispatched = dispatched.includes(room.id)
          return (
            <div
              key={room.id}
              onClick={() => onSelect(floor, room)}
              className="relative mb-1.5 cursor-pointer overflow-hidden rounded-md border bg-[#111827] p-3 transition hover:border-[#2A3F5A] hover:bg-[#141E30]"
              style={{ borderColor: `${s.color}66` }}
            >
              <div className="mb-1.5 flex items-center justify-between text-[9px] font-bold uppercase tracking-[0.12em]">
                <span style={{ color: s.color }}>▶ PRIORITY {room.priority}</span>
                <span style={{ color: s.color, letterSpacing: '0.1em' }}>{s.label}</span>
              </div>
              <div className="mb-0.5 text-[15px] font-bold text-[#E8EDF5]">
                {floor.label} — {room.label}
                {room.type === 'room' && room.label.match(/^\d+$/) ? '호' : ''}
              </div>
              <div className="mb-2 text-[11px] leading-snug text-[#5A6478]">{room.note}</div>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <SignalBars value={room.signal} />
                  <span className="font-mono text-[10px] text-[#3A4558]">{room.signal}%</span>
                </div>
                {room.personCount && (
                  <span className="text-[10px] font-semibold" style={{ color: s.color }}>
                    인원 {room.personCount}명
                  </span>
                )}
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation()
                  onDispatch(room.id)
                }}
                className="mt-2 flex w-full cursor-pointer items-center justify-center gap-1.5 rounded border px-2 py-1.5 text-[11px] font-semibold transition"
                style={
                  isDispatched
                    ? {
                        background: 'rgba(77,208,160,.1)',
                        borderColor: 'rgba(77,208,160,.3)',
                        color: '#4DD0A0',
                      }
                    : {
                        background: '#1A2D4A',
                        borderColor: '#2A4060',
                        color: '#4E88F6',
                      }
                }
              >
                {isDispatched ? '✓ 파견 완료' : '⬆ 구조팀 파견'}
              </button>
            </div>
          )
        })}
      </div>
      <div className="border-t border-[#1A2438] px-4 py-2.5">
        <div className="mb-1.5 text-[10px] font-bold uppercase tracking-[0.1em] text-[#4A5568]">
          신호 손실 구역
        </div>
        <div className="flex flex-wrap gap-1">
          {signalLost.map((z) => (
            <div
              key={z}
              className="rounded-sm border border-[#2A2A44] bg-[#1A1A2E] px-1.5 py-0.5 font-mono text-[10px] text-[#5A5A7A]"
            >
              {z}
            </div>
          ))}
        </div>
      </div>
    </>
  )
}
