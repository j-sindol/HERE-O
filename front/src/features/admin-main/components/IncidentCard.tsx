import { useNavigate } from 'react-router-dom'
import type { Incident, IncidentMode } from '@/types/incident'

type Props = {
  incident: Incident
}

const MODE_LABEL: Record<IncidentMode, string> = {
  FIRE: '화재',
  RESCUE: '구조',
}

const MODE_CLASS: Record<IncidentMode, string> = {
  FIRE: 'bg-status-fire text-white',
  RESCUE: 'bg-status-critical text-white',
}

function formatRelativeTime(iso: string): string {
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000)
  if (diff < 60) return `${diff}초 전`
  if (diff < 3600) return `${Math.floor(diff / 60)}분 전`
  return `${Math.floor(diff / 3600)}시간 전`
}

export function IncidentCard({ incident }: Props) {
  const navigate = useNavigate()

  return (
    <button
      type="button"
      onClick={() => navigate(`/buildings/${incident.buildingId}`)}
      className="anim-slide-up flex w-full flex-col gap-3 rounded-lg border border-border-default bg-surface-raised p-4 text-left transition hover:border-border-strong hover:bg-surface-raised-hover"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-0.5">
          <span className="truncate text-[14px] font-semibold text-text-primary">
            {incident.buildingName}
          </span>
          <span className="truncate text-[12px] text-text-secondary">{incident.address}</span>
        </div>
        <span
          className={`flex-shrink-0 rounded px-2 py-0.5 text-[11px] font-bold tracking-wide ${MODE_CLASS[incident.mode]}`}
        >
          {MODE_LABEL[incident.mode]}
        </span>
      </div>

      <div className="flex items-center gap-4 text-[12px] text-text-secondary">
        <span>
          활성 세대 <strong className="text-text-primary">{incident.activeHomeCount}</strong>
        </span>
        <span>발생 {formatRelativeTime(incident.startedAt)}</span>
        <span className="text-text-muted">
          갱신 {formatRelativeTime(incident.lastUpdatedAt)}
        </span>
        {incident.signalLoss && <span className="font-semibold text-status-fire">● 신호 끊김</span>}
      </div>
    </button>
  )
}
