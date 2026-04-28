import type { OcrStatus } from '@/types/floorPlan'

type Props = {
  status: OcrStatus | null
  isPolling?: boolean
  timedOut?: boolean
}

const LABEL: Record<OcrStatus, string> = {
  PENDING_UPLOAD: '업로드 대기',
  PROCESSING: 'OCR 처리 중',
  DONE: '완료',
  FAILED: '실패',
}

const CLASS: Record<OcrStatus, string> = {
  PENDING_UPLOAD: 'bg-surface-panel text-text-muted',
  PROCESSING: 'bg-action-secondary/15 text-action-secondary',
  DONE: 'bg-status-clear/15 text-status-clear',
  FAILED: 'bg-status-fire/15 text-status-fire',
}

export function OcrStatusBadge({ status, isPolling, timedOut }: Props) {
  if (!status) return null

  return (
    <div className="flex items-center gap-1.5">
      {isPolling && (
        <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-action-secondary" />
      )}
      <span className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${CLASS[status]}`}>
        {timedOut ? 'OCR 시간 초과' : LABEL[status]}
      </span>
    </div>
  )
}
