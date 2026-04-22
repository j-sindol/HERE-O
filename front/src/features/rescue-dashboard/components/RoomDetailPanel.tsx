import { STATUS } from '../constants/status'
import type { Room } from '../types'
import { PersonZoneDetail } from './PersonZoneDetail'
import { SignalBars } from './SignalBars'

type Props = {
  room: Room
  floorLabel: string
  dispatched: string[]
  onDispatch: (roomId: string) => void
  onBack: () => void
  onOpenInterior?: () => void
}

const ACTION_MAP: Record<
  Room['status'],
  { icon: string; title: string; desc: string }
> = {
  critical: {
    icon: '🚨',
    title: '즉시 진입 구조',
    desc: '생존자 확인됨. 화재 위험 존재 — 방화복 착용 필수. 최단 경로 진입 요망.',
  },
  person: {
    icon: '🟡',
    title: '표준 구조 절차',
    desc: '생존자 감지됨. 연기/화재 리스크 낮음. 2인 1조 진입 권장.',
  },
  fire: {
    icon: '🚫',
    title: '진입 금지 구역',
    desc: '신호 손실 및 화재 고위험. 외부 냉각 후 재평가 필요.',
  },
  clear: {
    icon: '✅',
    title: '진입 안전',
    desc: '재실 가능성 낮음. 이웃 구역 지원 이동 권장.',
  },
  unknown: {
    icon: '❓',
    title: '상황 불명',
    desc: '신호 손실로 내부 상태 불확인. 접근 전 팀장 판단 요망.',
  },
}

export function RoomDetailPanel({
  room,
  floorLabel,
  dispatched,
  onDispatch,
  onBack,
  onOpenInterior,
}: Props) {
  const s = STATUS[room.status]
  const action = ACTION_MAP[room.status]
  const isDispatched = dispatched.includes(room.id)

  return (
    <div className="anim-slide-in flex h-full flex-col">
      <div
        onClick={onBack}
        className="flex cursor-pointer items-center gap-2 border-b border-[#1A2438] px-4 py-3 text-[13px] font-medium text-[#4E88F6] hover:text-[#6B9EF8]"
      >
        ◀ 전체 목록
      </div>
      <div className="scrollbar-thin flex-1 overflow-y-auto px-4 py-3.5">
        <div className="mb-1 font-mono text-[11px] text-[#3A4558]">{floorLabel}</div>
        <div className="mb-0.5 text-[22px] font-bold text-[#E8EDF5]">
          {room.name}
        </div>
        <div
          className="mb-3.5 inline-flex items-center gap-1.5 rounded px-2.5 py-0.5 text-[11px] font-bold tracking-[0.08em]"
          style={{ background: s.bg, color: s.color, border: `1px solid ${s.color}66` }}
        >
          <div
            className="blink-dot h-1.5 w-1.5 rounded-full"
            style={{ background: s.color }}
          />
          {s.label}
        </div>

        {room.type === 'room' && (room.personProb ?? 0) > 0 && (
          <div className="mb-4">
            <div className="mb-2 text-[10px] font-bold uppercase tracking-[0.12em] text-[#3A4558]">
              인체 감지 (WiFi CSI)
            </div>
            <PersonZoneDetail room={room} />
            <div className="flex gap-4">
              <div>
                <div className="mb-0.5 text-[20px] font-bold" style={{ color: s.color }}>
                  {Math.round((room.personProb ?? 0) * 100)}%
                </div>
                <div className="text-[11px] text-[#4A5568]">감지 확률</div>
              </div>
              {room.personCount && (
                <div>
                  <div className="mb-0.5 text-[20px] font-bold" style={{ color: s.color }}>
                    {room.personCount}명
                  </div>
                  <div className="text-[11px] text-[#4A5568]">추정 인원</div>
                </div>
              )}
            </div>
            <div className="mt-2 h-2 overflow-hidden rounded bg-[#111827]">
              <div
                className="h-full rounded transition-all duration-500"
                style={{
                  width: `${(room.personProb ?? 0) * 100}%`,
                  background: s.color,
                }}
              />
            </div>
          </div>
        )}

        <div className="mb-4">
          <div className="mb-2 text-[10px] font-bold uppercase tracking-[0.12em] text-[#3A4558]">
            신호 강도
          </div>
          <div className="mb-1.5 flex items-center gap-3">
            <SignalBars value={room.signal} size={4} />
            <span
              className="font-mono text-[18px] font-bold"
              style={{
                color:
                  room.signal === 0
                    ? '#FF4444'
                    : room.signal < 50
                      ? '#F6C90E'
                      : '#4DD0A0',
              }}
            >
              {room.signal === 0 ? 'N/A' : `${room.signal}%`}
            </span>
          </div>
          {room.signal === 0 && (
            <div className="text-[11px] text-[#FF4444]">
              AP 응답 없음 — 장비 손상 또는 전원 차단
            </div>
          )}
        </div>

        {room.fireRisk && (
          <div className="mb-4">
            <div className="mb-2 text-[10px] font-bold uppercase tracking-[0.12em] text-[#3A4558]">
              화재 위험도
            </div>
            <div
              className="inline-flex rounded px-2.5 py-1 text-[11px] font-bold"
              style={{
                background:
                  room.fireRisk === 'HIGH'
                    ? 'rgba(255,68,68,.12)'
                    : room.fireRisk === 'MEDIUM'
                      ? 'rgba(255,107,0,.1)'
                      : 'rgba(77,208,160,.08)',
                color:
                  room.fireRisk === 'HIGH'
                    ? '#FF4444'
                    : room.fireRisk === 'MEDIUM'
                      ? '#FF6B00'
                      : '#4DD0A0',
                border: `1px solid ${room.fireRisk === 'HIGH' ? 'rgba(255,68,68,.3)' : room.fireRisk === 'MEDIUM' ? 'rgba(255,107,0,.2)' : 'rgba(77,208,160,.2)'}`,
              }}
            >
              {room.fireRisk}
            </div>
          </div>
        )}

        <div className="rounded-md border border-[#1E2D42] bg-[#111827] p-3">
          <div className="mb-1.5 text-lg">{action.icon}</div>
          <div className="mb-1 text-[13px] font-semibold text-[#E8EDF5]">{action.title}</div>
          <div className="text-[11px] leading-relaxed text-[#4A5568]">{action.desc}</div>
        </div>

        {onOpenInterior && room.type === 'room' && (
          <button
            onClick={onOpenInterior}
            className="mt-3 flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-md border border-[#2A4060] bg-[#1A2D4A] px-2.5 py-2.5 text-[12px] font-semibold text-[#4E88F6] transition hover:bg-[#203854]"
          >
            내부 도면 보기 ▶
          </button>
        )}

        <button
          onClick={() => onDispatch(room.id)}
          className="mt-3 flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-md border-0 px-3 py-3 text-[13px] font-bold transition"
          style={
            isDispatched
              ? {
                  background: 'rgba(77,208,160,.15)',
                  border: '1px solid rgba(77,208,160,.3)',
                  color: '#4DD0A0',
                }
              : { background: '#FF6B00', color: '#fff' }
          }
        >
          {isDispatched ? '✓ 파견 완료' : '⬆ 구조팀 파견'}
        </button>
      </div>
    </div>
  )
}
