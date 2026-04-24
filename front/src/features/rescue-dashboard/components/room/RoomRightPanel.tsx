import type { Status } from '../../types'
import { useDashboardStore } from '../../stores/dashboardStore'
import { useBuilding } from '../../hooks/useBuilding'

const ACCENT: Record<Status, string> = {
  critical: '#FF6B00',
  person: '#F6C90E',
  fire: '#FF4444',
  clear: '#4DD0A0',
  unknown: '#4A5568',
}

const STATUS_LABEL: Record<Status, string> = {
  critical: 'CRITICAL',
  person: 'PERSON',
  fire: 'FIRE',
  clear: 'CLEAR',
  unknown: 'UNKNOWN',
}

const ACTION_TITLE: Record<Status, string> = {
  critical: '긴급 구조 진입',
  person: '구조 접근',
  fire: '진입 금지',
  clear: '상태 양호',
  unknown: '신호 확인 필요',
}

const ACTION_DESC: Record<Status, string> = {
  critical: '계단 진입 경로 확인 후 소화기\n연기 차단 조치 필요.',
  person: '접근 가능 경로 확인 후 진입.\n생존자 추정 위치 재확인.',
  fire: '화재 활성 구역. 소화 후\n재확인 필요.',
  clear: '감지된 이상 없음. 모니터 유지.',
  unknown: '센서 신호 불량.\n직접 확인 필요.',
}

export function RoomRightPanel() {
  const view = useDashboardStore((s) => s.view)
  const dispatch = useDashboardStore((s) => s.dispatch)
  const dispatched = useDashboardStore((s) => s.dispatched)

  const building = useBuilding()

  if (view.mode !== 'room') return null
  const floor = building.floors.find((f) => f.id === view.floorId)
  const room = floor?.rooms.find((r) => r.id === view.roomId)
  if (!floor || !room) return null

  const accent = ACCENT[room.status]
  const isDispatched = dispatched.has(room.id)
  const prob = Math.round((room.personProb ?? 0) * 100)
  const signalQuality =
    room.signal >= 70 ? '양호' : room.signal >= 40 ? '보통' : room.signal > 0 ? '불안정' : '없음'
  const signalColor = room.signal >= 70 ? '#4DD0A0' : room.signal >= 40 ? '#F6C90E' : '#FF6B00'
  const occupantText = room.occupants > 0 ? ` ${room.occupants}명 추정.` : ''

  return (
    <div className="flex w-[300px] flex-shrink-0 flex-col border-l border-border-subtle bg-surface-panel">
      {/* Detail header */}
      <div className="flex flex-col gap-2 border-b border-border-subtle px-4 py-3">
        <span className="text-[22px] font-bold text-text-primary">{room.name}</span>
        <span
          className="self-start rounded px-2 py-1 text-[10px] font-bold tracking-wide"
          style={{
            color: accent,
            background: `${accent}26`,
            border: `1px solid ${accent}80`,
          }}
        >
          ● {STATUS_LABEL[room.status]}
        </span>
      </div>

      <div className="flex-1 overflow-y-auto scrollbar-thin px-4 py-4 space-y-4">
        {/* Detection probability */}
        <div>
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-bold uppercase tracking-wide text-text-muted">
              감지 확률
            </span>
            <span className="text-[18px] font-bold text-status-person">{prob}%</span>
          </div>
          <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-surface-raised">
            <div
              className="h-full rounded-full bg-status-person transition-all"
              style={{ width: `${prob}%` }}
            />
          </div>
        </div>

        {/* Signal quality */}
        <div>
          <p className="mb-1.5 text-[10px] font-bold uppercase tracking-wide text-text-muted">
            신호 품질
          </p>
          <div className="rounded-md border border-border-subtle bg-surface-raised px-3 py-2.5 space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-[11px] text-text-secondary">CSI 커버리지</span>
              <span className="text-[11px] font-semibold" style={{ color: signalColor }}>
                {room.signal}% {signalQuality}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-[11px] text-text-secondary">AP 응답</span>
              <span className="text-[11px] font-semibold text-status-clear">
                {room.signal > 0 ? '정상' : '손실'}
              </span>
            </div>
          </div>
        </div>

        {/* Recommended action */}
        <div>
          <p className="mb-1.5 text-[10px] font-bold uppercase tracking-wide text-text-muted">
            권장 조치
          </p>
          <div className="rounded-md border border-border-subtle bg-surface-raised px-3 py-3">
            <p className="text-[13px] font-semibold text-text-primary">
              {ACTION_TITLE[room.status]}
            </p>
            <p className="mt-1 whitespace-pre-line text-[11px] text-text-muted">
              {ACTION_DESC[room.status]}
              {occupantText}
            </p>
          </div>
        </div>
      </div>

      {/* Dispatch button */}
      <div className="border-t border-border-subtle px-4 py-3">
        <button
          onClick={() => dispatch(room.id)}
          disabled={isDispatched}
          className="w-full rounded-md bg-action-primary py-3 text-[13px] font-bold text-white transition hover:opacity-90 disabled:opacity-50"
        >
          {isDispatched ? '✓ 출동 요청됨' : '출동 지시'}
        </button>
      </div>
    </div>
  )
}
