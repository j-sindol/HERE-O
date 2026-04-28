import { useState } from 'react'
import { deleteBuilding } from '@/features/building-install/api/deleteBuilding'
import { useBuildingsStore } from '@/stores/buildingsStore'
import { handleApiError } from '@/lib/handleApiError'
import { toast } from '@/lib/toast'
import type { Building } from '@/types/building'

type Props = {
  building: Building
  onClose: () => void
}

export function DeleteBuildingDialog({ building, onClose }: Props) {
  const [loading, setLoading] = useState(false)
  const removeBuilding = useBuildingsStore((s) => s.removeBuilding)

  async function handleConfirm() {
    setLoading(true)
    try {
      await deleteBuilding(building.buildingId)
      removeBuilding(building.buildingId)
      toast.success(`${building.name} 건물이 삭제되었습니다.`)
      onClose()
    } catch (err) {
      handleApiError(err)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="w-full max-w-sm rounded-lg border border-border-default bg-surface-panel p-6 shadow-xl">
        <h2 className="mb-2 text-[15px] font-bold text-text-primary">건물 삭제</h2>
        <p className="mb-1 text-[13px] text-text-secondary">
          아래 건물을 삭제합니다. 이 작업은 되돌릴 수 없습니다.
        </p>
        <p className="mb-5 text-[13px] font-semibold text-text-primary">{building.name}</p>

        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={loading}
            className="rounded border border-border-default bg-surface-base px-4 py-1.5 text-[13px] text-text-secondary transition hover:bg-surface-raised disabled:opacity-50"
          >
            취소
          </button>
          <button
            type="button"
            onClick={handleConfirm}
            disabled={loading}
            className="rounded bg-status-fire px-4 py-1.5 text-[13px] font-semibold text-white transition hover:opacity-80 disabled:opacity-50"
          >
            {loading ? '삭제 중…' : '삭제'}
          </button>
        </div>
      </div>
    </div>
  )
}
