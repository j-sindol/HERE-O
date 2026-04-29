import { useParams, useNavigate } from 'react-router-dom'
import { IncidentDetail } from '@/features/incidents-history'

export default function IncidentDetailPage() {
  const { incidentId } = useParams<{ incidentId: string }>()
  const navigate = useNavigate()
  const id = Number(incidentId)

  if (!incidentId || isNaN(id)) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <span className="text-sm text-text-muted">잘못된 이벤트 ID입니다.</span>
      </div>
    )
  }

  return (
    <div className="flex flex-1 flex-col">
      <div className="flex items-center gap-3 border-b border-border-subtle bg-surface-panel px-6 py-3">
        <button
          type="button"
          onClick={() => navigate('/incidents')}
          className="rounded border border-border-default bg-surface-base px-2 py-1 text-[11px] font-semibold text-text-secondary transition hover:bg-surface-raised"
        >
          ◀ 이벤트 이력
        </button>
      </div>
      <IncidentDetail incidentId={id} />
    </div>
  )
}
