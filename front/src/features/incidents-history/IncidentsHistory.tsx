import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getIncidents } from './api/getIncidents'
import { handleApiError } from '@/lib/handleApiError'
import type { Incident, IncidentMode, IncidentStatus } from '@/types/incident'
import type { Pagination } from '@/types/api'

const PAGE_SIZE = 20

const MODE_LABEL: Record<IncidentMode, string> = { FIRE: '화재', RESCUE: '구조' }
const MODE_CLASS: Record<IncidentMode, string> = {
  FIRE: 'bg-status-fire text-white',
  RESCUE: 'bg-status-critical text-white',
}
const STATUS_LABEL: Record<IncidentStatus, string> = { ACTIVE: '진행 중', CLOSED: '종료' }
const STATUS_CLASS: Record<IncidentStatus, string> = {
  ACTIVE: 'text-status-fire font-semibold',
  CLOSED: 'text-text-muted',
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString('ko-KR', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatDuration(startedAt: string, endedAt: string | null | undefined): string {
  if (!endedAt) return '진행 중'
  const ms = new Date(endedAt).getTime() - new Date(startedAt).getTime()
  const minutes = Math.floor(ms / 60000)
  if (minutes < 60) return `${minutes}분`
  return `${Math.floor(minutes / 60)}시간 ${minutes % 60}분`
}

export function IncidentsHistory() {
  const navigate = useNavigate()

  const [statusFilter, setStatusFilter] = useState<IncidentStatus | ''>('')
  const [modeFilter, setModeFilter] = useState<IncidentMode | ''>('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [page, setPage] = useState(0)
  const [result, setResult] = useState<Pagination<Incident> | null>(null)

  useEffect(() => {
    void (async () => {
      try {
        const data = await getIncidents({
          ...(statusFilter && { status: statusFilter }),
          ...(modeFilter && { mode: modeFilter }),
          ...(fromDate && { from: fromDate + 'T00:00:00Z' }),
          ...(toDate && { to: toDate + 'T23:59:59Z' }),
          page,
          size: PAGE_SIZE,
        })
        setResult(data)
      } catch (err) {
        handleApiError(err)
      }
    })()
  }, [statusFilter, modeFilter, fromDate, toDate, page])

  function handleFilterChange<T extends string>(setter: (v: T | '') => void) {
    return (e: React.ChangeEvent<HTMLSelectElement | HTMLInputElement>) => {
      setter(e.target.value as T | '')
      setPage(0)
    }
  }

  return (
    <div className="flex flex-1 flex-col gap-6 p-6">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-text-primary">이벤트 이력</h2>
        {result && <span className="text-[12px] text-text-muted">총 {result.totalElements}건</span>}
      </div>

      {/* Filter bar */}
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border-default bg-surface-raised p-3">
        <select
          value={statusFilter}
          onChange={handleFilterChange<IncidentStatus>(setStatusFilter)}
          className="rounded border border-border-default bg-surface-base px-2 py-1 text-[12px] text-text-primary focus:border-action-primary focus:outline-none"
        >
          <option value="">상태: 전체</option>
          <option value="ACTIVE">진행 중</option>
          <option value="CLOSED">종료</option>
        </select>

        <select
          value={modeFilter}
          onChange={handleFilterChange<IncidentMode>(setModeFilter)}
          className="rounded border border-border-default bg-surface-base px-2 py-1 text-[12px] text-text-primary focus:border-action-primary focus:outline-none"
        >
          <option value="">유형: 전체</option>
          <option value="FIRE">화재</option>
          <option value="RESCUE">구조</option>
        </select>

        <div className="flex items-center gap-1.5">
          <span className="text-[12px] text-text-muted">시작일</span>
          <input
            type="date"
            value={fromDate}
            onChange={handleFilterChange(setFromDate)}
            className="rounded border border-border-default bg-surface-base px-2 py-1 text-[12px] text-text-primary focus:border-action-primary focus:outline-none"
          />
        </div>

        <div className="flex items-center gap-1.5">
          <span className="text-[12px] text-text-muted">종료일</span>
          <input
            type="date"
            value={toDate}
            onChange={handleFilterChange(setToDate)}
            className="rounded border border-border-default bg-surface-base px-2 py-1 text-[12px] text-text-primary focus:border-action-primary focus:outline-none"
          />
        </div>

        {(statusFilter || modeFilter || fromDate || toDate) && (
          <button
            type="button"
            onClick={() => {
              setStatusFilter('')
              setModeFilter('')
              setFromDate('')
              setToDate('')
              setPage(0)
            }}
            className="text-[12px] text-text-muted hover:text-text-secondary"
          >
            초기화
          </button>
        )}
      </div>

      {/* Incident list */}
      {result === null ? (
        <div className="flex flex-1 items-center justify-center">
          <span className="text-sm text-text-muted">불러오는 중…</span>
        </div>
      ) : result.items.length === 0 ? (
        <div className="flex flex-1 items-center justify-center">
          <span className="text-sm text-text-muted">이벤트 이력이 없습니다.</span>
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          {result.items.map((incident) => (
            <button
              key={incident.incidentId}
              type="button"
              onClick={() => navigate(`/incidents/${incident.incidentId}`)}
              className="flex flex-col gap-2 rounded-lg border border-border-default bg-surface-raised p-4 text-left transition hover:border-border-strong hover:bg-surface-raised"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-[14px] font-semibold text-text-primary">
                      {incident.buildingName}
                    </span>
                    <span
                      className={`flex-shrink-0 rounded px-1.5 py-0.5 text-[11px] font-bold ${MODE_CLASS[incident.mode]}`}
                    >
                      {MODE_LABEL[incident.mode]}
                    </span>
                  </div>
                  <span className="truncate text-[12px] text-text-muted">{incident.address}</span>
                </div>
                <span className={`flex-shrink-0 text-[12px] ${STATUS_CLASS[incident.status]}`}>
                  {STATUS_LABEL[incident.status]}
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-4 text-[12px] text-text-secondary">
                <span>발생 {formatDate(incident.startedAt)}</span>
                <span>소요 {formatDuration(incident.startedAt, incident.endedAt)}</span>
                {incident.status === 'ACTIVE' && (
                  <span>
                    활성 세대{' '}
                    <strong className="text-text-primary">{incident.activeHomeCount}</strong>
                  </span>
                )}
                <span className="text-text-muted">
                  갱신 {formatDate(incident.lastUpdatedAt)}
                </span>
                {incident.signalLoss && (
                  <span className="font-semibold text-status-fire">● 신호 끊김</span>
                )}
              </div>
            </button>
          ))}
        </div>
      )}

      {/* Pagination */}
      {result && result.totalPages > 1 && (
        <div className="flex items-center justify-center gap-2">
          <button
            type="button"
            onClick={() => setPage((p) => Math.max(0, p - 1))}
            disabled={page === 0}
            className="rounded border border-border-default px-3 py-1 text-[12px] text-text-secondary transition hover:bg-surface-raised disabled:opacity-40"
          >
            이전
          </button>
          <span className="text-[12px] text-text-muted">
            {page + 1} / {result.totalPages}
          </span>
          <button
            type="button"
            onClick={() => setPage((p) => Math.min(result.totalPages - 1, p + 1))}
            disabled={page >= result.totalPages - 1}
            className="rounded border border-border-default px-3 py-1 text-[12px] text-text-secondary transition hover:bg-surface-raised disabled:opacity-40"
          >
            다음
          </button>
        </div>
      )}
    </div>
  )
}
