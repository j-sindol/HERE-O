import type { Status } from '../../types'

type Props = {
  status: Status
  className?: string
}

const COLOR_CLASS: Record<Status, string> = {
  critical: 'bg-status-critical',
  person: 'bg-status-person',
  fire: 'bg-status-fire',
  clear: 'bg-status-clear',
  unknown: 'bg-status-unknown',
}

const PULSE_CLASS: Record<Status, string> = {
  critical: 'pulse-critical',
  person: 'pulse-person',
  fire: 'pulse-fire',
  clear: '',
  unknown: '',
}

export function StatusDot({ status, className }: Props) {
  return (
    <div
      className={`h-1.5 w-1.5 flex-shrink-0 rounded-full ${COLOR_CLASS[status]} ${PULSE_CLASS[status]} ${className ?? ''}`}
    />
  )
}
