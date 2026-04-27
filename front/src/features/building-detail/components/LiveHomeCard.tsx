import type { Home } from '@/types/building'
import type { IncidentMode } from '@/types/incident'

type Props = {
  home: Home
  mode: IncidentMode
}

const STATUS_CLASS: Record<string, string> = {
  STABLE: 'text-status-clear',
  WEAK: 'text-status-person',
  NONE: 'text-text-muted',
  UNKNOWN: 'text-text-muted',
}

const STATUS_LABEL: Record<string, string> = {
  STABLE: '안정',
  WEAK: '위험',
  NONE: '감지 없음',
  UNKNOWN: '불명',
}

export function LiveHomeCard({ home, mode }: Props) {
  const { liveState } = home
  const isTarget = liveState !== null
  const dimmed = mode === 'RESCUE' && !isTarget

  return (
    <div
      className={`flex flex-col gap-2 rounded-lg border p-3 transition ${
        dimmed
          ? 'border-border-subtle bg-surface-panel opacity-40'
          : isTarget
            ? 'border-border-default bg-surface-raised'
            : 'border-border-subtle bg-surface-panel'
      }`}
    >
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-semibold text-text-primary">{home.homeNumber}</span>
        {dimmed && <span className="text-[10px] text-text-muted">대상 외</span>}
      </div>

      {liveState ? (
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-3 text-[12px]">
            <span
              className={`font-semibold ${STATUS_CLASS[liveState.status] ?? 'text-text-muted'}`}
            >
              {STATUS_LABEL[liveState.status] ?? liveState.status}
            </span>
            <span className="text-text-secondary">
              인원 <strong className="text-text-primary">{liveState.personCount}</strong>명
            </span>
            <span className="text-text-secondary">{liveState.tmp.toFixed(1)}°C</span>
          </div>
          {liveState.aliveEspNodes.length > 0 && (
            <span className="text-[11px] text-text-muted">
              ESP {liveState.aliveEspNodes.length}개 활성
            </span>
          )}
        </div>
      ) : (
        <span className="text-[12px] text-text-muted">데이터 없음</span>
      )}
    </div>
  )
}
