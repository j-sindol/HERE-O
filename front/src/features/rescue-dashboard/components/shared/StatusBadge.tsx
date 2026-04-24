import type { Status } from '../../types'

type Props = {
  status: Status
  className?: string
}

const STATUS_LABEL: Record<Status, string> = {
  critical: '요구조',
  person: '인원 감지',
  fire: '화재',
  clear: '안전',
  unknown: '신호 불량',
}

const BG: Record<Status, string> = {
  critical: 'rgba(255,107,0,0.14)',
  person: 'rgba(246,201,14,0.12)',
  fire: 'rgba(255,68,68,0.14)',
  clear: 'rgba(77,208,160,0.12)',
  unknown: 'rgba(74,85,104,0.14)',
}

const BORDER: Record<Status, string> = {
  critical: 'rgba(255,107,0,0.35)',
  person: 'rgba(246,201,14,0.35)',
  fire: 'rgba(255,68,68,0.35)',
  clear: 'rgba(77,208,160,0.35)',
  unknown: 'rgba(74,85,104,0.35)',
}

const TEXT_CLASS: Record<Status, string> = {
  critical: 'text-status-critical',
  person: 'text-status-person',
  fire: 'text-status-fire',
  clear: 'text-status-clear',
  unknown: 'text-status-unknown',
}

export function StatusBadge({ status, className }: Props) {
  return (
    <span
      className={`rounded border px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide ${TEXT_CLASS[status]} ${className ?? ''}`}
      style={{ background: BG[status], borderColor: BORDER[status] }}
    >
      {STATUS_LABEL[status]}
    </span>
  )
}
