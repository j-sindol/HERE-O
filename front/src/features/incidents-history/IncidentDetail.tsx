import { useEffect, useState } from 'react'
import { getIncidentDetail } from './api/getIncidentDetail'
import { handleApiError } from '@/lib/handleApiError'
import type {
  IncidentDetail as IncidentDetailType,
  IncidentMode,
  IncidentSnapshot,
  LiveStatus,
} from '@/types/incident'

const MODE_LABEL: Record<IncidentMode, string> = { FIRE: '화재', RESCUE: '구조' }
const MODE_CLASS: Record<IncidentMode, string> = {
  FIRE: 'bg-status-fire text-white',
  RESCUE: 'bg-status-critical text-white',
}

const STATUS_LABEL: Record<LiveStatus, string> = {
  STABLE: '안정',
  WEAK: '위험',
  NONE: '감지 없음',
  UNKNOWN: '불명',
}
const STATUS_CLASS: Record<LiveStatus, string> = {
  STABLE: 'text-status-clear',
  WEAK: 'text-status-person',
  NONE: 'text-text-muted',
  UNKNOWN: 'text-text-muted',
}

function formatDateTime(iso: string): string {
  return new Date(iso).toLocaleString('ko-KR', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

function formatDuration(startedAt: string, endedAt: string | null): string {
  const end = endedAt ? new Date(endedAt).getTime() : Date.now()
  const ms = end - new Date(startedAt).getTime()
  const minutes = Math.floor(ms / 60000)
  if (minutes < 60) return `${minutes}분`
  return `${Math.floor(minutes / 60)}시간 ${minutes % 60}분`
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString('ko-KR', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  })
}

type Props = { incidentId: number }

export function IncidentDetail({ incidentId }: Props) {
  const [detail, setDetail] = useState<IncidentDetailType | null>(null)
  const [step, setStep] = useState(0)

  useEffect(() => {
    void (async () => {
      try {
        const data = await getIncidentDetail(incidentId)
        setStep(0)
        setDetail(data)
      } catch (err) {
        handleApiError(err)
      }
    })()
  }, [incidentId])

  if (!detail) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <span className="text-sm text-text-muted">불러오는 중…</span>
      </div>
    )
  }

  // Unique sorted timestamps from snapshots
  const timestamps = [...new Set(detail.snapshots.map((s) => s.snapshotAt))].sort()
  const currentTimestamp = timestamps[step] ?? null
  const currentSnaps = currentTimestamp
    ? detail.snapshots.filter((s) => s.snapshotAt === currentTimestamp)
    : []

  return (
    <div className="flex flex-1 flex-col gap-6 p-6">
      {/* Header */}
      <div className="flex flex-col gap-3 rounded-lg border border-border-default bg-surface-raised p-5">
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-col gap-1">
            <div className="flex items-center gap-2">
              <span className="text-[18px] font-bold text-text-primary">
                이벤트 #{detail.incidentId}
              </span>
              <span
                className={`rounded px-2 py-0.5 text-[11px] font-bold ${MODE_CLASS[detail.mode]}`}
              >
                {MODE_LABEL[detail.mode]}
              </span>
              <span
                className={`text-[12px] font-semibold ${detail.status === 'ACTIVE' ? 'text-status-fire' : 'text-text-muted'}`}
              >
                {detail.status === 'ACTIVE' ? '진행 중' : '종료됨'}
              </span>
            </div>
            <span className="font-mono text-[12px] text-text-muted">
              발화 세대: {detail.ignitionHomeId}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap gap-x-6 gap-y-1 text-[12px] text-text-secondary">
          <div className="flex gap-1.5">
            <span className="text-text-muted">발생</span>
            <span>{formatDateTime(detail.startedAt)}</span>
          </div>
          {detail.endedAt && (
            <div className="flex gap-1.5">
              <span className="text-text-muted">종료</span>
              <span>{formatDateTime(detail.endedAt)}</span>
            </div>
          )}
          <div className="flex gap-1.5">
            <span className="text-text-muted">소요</span>
            <span>{formatDuration(detail.startedAt, detail.endedAt)}</span>
          </div>
          {detail.endedBy && (
            <div className="flex gap-1.5">
              <span className="text-text-muted">종료자</span>
              <span>{detail.endedBy}</span>
            </div>
          )}
          <div className="flex gap-1.5">
            <span className="text-text-muted">스냅샷</span>
            <span>{timestamps.length}단계</span>
          </div>
        </div>
      </div>

      {/* Snapshot timeline */}
      {timestamps.length === 0 ? (
        <div className="flex flex-1 items-center justify-center">
          <span className="text-sm text-text-muted">스냅샷 데이터가 없습니다.</span>
        </div>
      ) : (
        <div className="flex flex-1 flex-col gap-4">
          <h3 className="text-[13px] font-semibold uppercase tracking-wide text-text-muted">
            점유 타임라인
          </h3>

          {/* Slider */}
          <div className="flex flex-col gap-2 rounded-lg border border-border-default bg-surface-raised p-4">
            <div className="flex items-center justify-between">
              <span className="text-[12px] text-text-secondary">
                {currentTimestamp ? formatTime(currentTimestamp) : '—'}
              </span>
              <span className="text-[12px] text-text-muted">
                {step + 1} / {timestamps.length}
              </span>
            </div>
            <input
              type="range"
              min={0}
              max={timestamps.length - 1}
              value={step}
              onChange={(e) => setStep(Number(e.target.value))}
              className="w-full accent-action-primary"
            />
            <div className="flex justify-between text-[10px] text-text-muted">
              <span>{formatTime(timestamps[0])}</span>
              <span>{formatTime(timestamps[timestamps.length - 1])}</span>
            </div>
          </div>

          {/* Home snapshots for current step */}
          {currentSnaps.length === 0 ? (
            <p className="text-[12px] text-text-muted">이 시점의 스냅샷이 없습니다.</p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {currentSnaps.map((snap) => (
                <SnapshotHomeCard key={snap.homeId} snap={snap} />
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function SnapshotHomeCard({ snap }: { snap: IncidentSnapshot }) {
  return (
    <div className="flex flex-col gap-2 rounded-lg border border-border-default bg-surface-raised p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="truncate font-mono text-[12px] font-semibold text-text-primary">
          {snap.homeId}
        </span>
        <span className={`flex-shrink-0 text-[11px] font-semibold ${STATUS_CLASS[snap.status]}`}>
          {STATUS_LABEL[snap.status]}
        </span>
      </div>

      <div className="flex items-center gap-3 text-[12px] text-text-secondary">
        <span>
          인원 <strong className="text-text-primary">{snap.personCount}</strong>명
        </span>
        {snap.aliveNodeEspNums.length > 0 && <span>ESP {snap.aliveNodeEspNums.join(', ')}</span>}
      </div>

      {snap.personPositions.length > 0 && (
        <div className="flex flex-col gap-0.5">
          {snap.personPositions.map((pos, i) => (
            <div key={i} className="flex items-center justify-between text-[11px]">
              <span className="text-text-secondary">{pos.label}</span>
              <span className="text-text-muted">{Math.round(pos.confidence * 100)}%</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
