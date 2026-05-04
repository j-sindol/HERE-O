import { useEffect, useRef, useState } from 'react'
import { useFloorPlanUpload } from '../hooks/useFloorPlanUpload'
import { useFloorPlanOcrSubscription } from '../hooks/useFloorPlanOcrSubscription'
import { OcrStatusBadge } from './OcrStatusBadge'
import { toast } from '@/lib/toast'
import type { FloorPlanCategory, OcrStatus } from '@/types/floorPlan'

const OCR_TIMEOUT_MS = 60_000

type Props = {
  buildingId: number
  category: FloorPlanCategory
  label: string
  onUploaded?: () => void
}

const STEP_TEXT: Record<string, string> = {
  presigning: 'URL 발급 중…',
  uploading: '업로드 중…',
  committing: '등록 중…',
}

export function FloorPlanUploadCard({ buildingId, category, label, onUploaded }: Props) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [typeCode, setTypeCode] = useState('A')

  // pendingFloorPlanId: 업로드 완료 후 push를 기다리는 도면 ID
  const [pendingFloorPlanId, setPendingFloorPlanId] = useState<number | null>(null)
  const [ocrStatus, setOcrStatus] = useState<OcrStatus | null>(null)
  const [timedOut, setTimedOut] = useState(false)

  const { step, progress, upload, reset } = useFloorPlanUpload({ buildingId, category, typeCode })

  // STOMP push 구독 — pendingFloorPlanId와 일치하는 push만 처리
  useFloorPlanOcrSubscription(buildingId, (payload) => {
    if (payload.data.floorPlanId !== pendingFloorPlanId) return
    setOcrStatus(payload.data.ocrStatus)
  })

  // 60초 fallback: push 미수신 시 재로드 안내
  useEffect(() => {
    if (!pendingFloorPlanId || timedOut) return
    const timer = setTimeout(() => setTimedOut(true), OCR_TIMEOUT_MS)
    return () => clearTimeout(timer)
  }, [pendingFloorPlanId, timedOut])

  useEffect(() => {
    if (timedOut) toast.error('OCR 처리가 60초를 초과했습니다. 나중에 다시 확인해 주세요.')
  }, [timedOut])

  useEffect(() => {
    if (ocrStatus === 'DONE') {
      toast.success('OCR 처리가 완료되었습니다.')
      onUploaded?.()
    } else if (ocrStatus === 'FAILED') {
      toast.error('OCR 처리에 실패했습니다. 도면 이미지를 확인해 주세요.')
    }
  }, [ocrStatus, onUploaded])

  async function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    e.target.value = ''

    const result = await upload(file)
    if (!result) {
      toast.error(`${label} 업로드에 실패했습니다.`)
      return
    }
    toast.success('도면이 업로드되었습니다. OCR 처리 중…')
    setOcrStatus('PROCESSING')
    setTimedOut(false)
    setPendingFloorPlanId(result.floorPlanId)
  }

  const busy = step === 'presigning' || step === 'uploading' || step === 'committing'
  const isWaiting = pendingFloorPlanId !== null && ocrStatus === 'PROCESSING' && !timedOut

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-border-default bg-surface-raised p-4">
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-semibold text-text-primary">{label}</span>
        <OcrStatusBadge status={ocrStatus} isPolling={isWaiting} timedOut={timedOut} />
      </div>

      {/* TypeCode input */}
      <label className="flex items-center gap-3">
        <span className="w-16 flex-shrink-0 text-[12px] text-text-secondary">타입 코드</span>
        <input
          type="text"
          value={typeCode}
          onChange={(e) => setTypeCode(e.target.value.toUpperCase())}
          placeholder="예: A"
          maxLength={10}
          disabled={busy}
          className="w-24 rounded border border-border-default bg-surface-base px-2 py-1 text-[12px] font-mono text-text-primary placeholder:text-text-muted focus:border-action-primary focus:outline-none disabled:opacity-50"
        />
        <span className="text-[11px] text-text-muted">같은 타입은 여러 층/집에서 공유 가능</span>
      </label>

      {/* Progress bar */}
      {busy && (
        <div className="flex items-center gap-2">
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-panel">
            <div
              className="h-full rounded-full bg-action-primary transition-all duration-200"
              style={{ width: `${progress}%` }}
            />
          </div>
          <span className="flex-shrink-0 text-[11px] text-text-muted">{STEP_TEXT[step]}</span>
        </div>
      )}

      {/* Action buttons */}
      <div className="flex items-center gap-2">
        <input
          ref={fileInputRef}
          type="file"
          accept="image/*"
          className="hidden"
          onChange={handleFileChange}
        />
        <button
          type="button"
          onClick={() => {
            reset()
            setPendingFloorPlanId(null)
            setOcrStatus(null)
            setTimedOut(false)
            fileInputRef.current?.click()
          }}
          disabled={busy || !typeCode.trim()}
          className="rounded border border-border-default bg-surface-base px-3 py-1.5 text-[12px] text-text-secondary transition hover:border-action-primary hover:text-action-primary disabled:opacity-50"
        >
          도면 업로드
        </button>
        {step === 'error' && (
          <button
            type="button"
            onClick={() => {
              reset()
              setPendingFloorPlanId(null)
              setOcrStatus(null)
              setTimedOut(false)
            }}
            className="text-[11px] text-status-fire hover:underline"
          >
            초기화
          </button>
        )}
      </div>
    </div>
  )
}
