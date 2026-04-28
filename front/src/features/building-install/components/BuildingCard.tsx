import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { DeleteBuildingDialog } from '@/features/building-install/components/DeleteBuildingDialog'
import type { Building } from '@/types/building'

type Props = {
  building: Building
}

export function BuildingCard({ building }: Props) {
  const navigate = useNavigate()
  const [showDelete, setShowDelete] = useState(false)

  return (
    <>
      <div className="flex items-center justify-between gap-3 rounded-lg border border-border-default bg-surface-raised p-4 transition hover:border-border-strong">
        <button
          type="button"
          onClick={() => navigate(`/buildings/${building.buildingId}`)}
          className="flex min-w-0 flex-1 flex-col gap-1 text-left"
        >
          <div className="flex items-center gap-2">
            <span className="truncate text-[14px] font-semibold text-text-primary">
              {building.name}
            </span>
            {building.hasActiveIncident && (
              <span className="flex-shrink-0 rounded bg-status-fire px-1.5 py-0.5 text-[10px] font-bold text-white">
                화재
              </span>
            )}
          </div>
          <span className="truncate text-[12px] text-text-secondary">{building.address}</span>
          <div className="flex gap-3 text-[11px] text-text-muted">
            <span>코드 {building.buildingCode}</span>
            <span>{building.floorCount}층</span>
          </div>
        </button>

        <button
          type="button"
          onClick={() => setShowDelete(true)}
          className="flex-shrink-0 rounded border border-border-default bg-surface-base px-2.5 py-1 text-[12px] text-text-secondary transition hover:border-status-fire hover:text-status-fire"
        >
          삭제
        </button>
      </div>

      {showDelete && (
        <DeleteBuildingDialog building={building} onClose={() => setShowDelete(false)} />
      )}
    </>
  )
}
