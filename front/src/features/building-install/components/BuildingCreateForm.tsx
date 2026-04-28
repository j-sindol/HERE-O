import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { createBuilding } from '@/features/building-install/api/createBuilding'
import { handleApiError } from '@/lib/handleApiError'
import { toast } from '@/lib/toast'
import type { BuildingFloorInput } from '@/types/building'

type FloorRow = {
  floorNumber: number
  homeCount: number
}

function makeDefaultFloors(count: number): FloorRow[] {
  return Array.from({ length: count }, (_, i) => ({ floorNumber: i + 1, homeCount: 4 }))
}

export function BuildingCreateForm() {
  const navigate = useNavigate()
  const [loading, setLoading] = useState(false)
  const [name, setName] = useState('')
  const [address, setAddress] = useState('')
  const [buildingCode, setBuildingCode] = useState('')
  const [floorCount, setFloorCount] = useState(5)
  const [floors, setFloors] = useState<FloorRow[]>(() => makeDefaultFloors(5))

  function handleFloorCountChange(val: number) {
    const next = Math.max(1, Math.min(50, val))
    setFloorCount(next)
    setFloors((prev) => {
      if (next > prev.length) {
        const added = Array.from({ length: next - prev.length }, (_, i) => ({
          floorNumber: prev.length + i + 1,
          homeCount: 4,
        }))
        return [...prev, ...added]
      }
      return prev.slice(0, next)
    })
  }

  function updateFloor(idx: number, field: keyof BuildingFloorInput, value: number) {
    setFloors((prev) => prev.map((f, i) => (i === idx ? { ...f, [field]: value } : f)))
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!name.trim() || !address.trim() || !buildingCode.trim()) {
      toast.error('건물명, 주소, 건물 코드를 모두 입력해 주세요.')
      return
    }

    setLoading(true)
    try {
      const res = await createBuilding({
        name: name.trim(),
        address: address.trim(),
        buildingCode: buildingCode.trim(),
        floors,
      })
      toast.success(`${res.name} 건물이 등록되었습니다. (총 ${res.totalHomeCount}세대)`)
      navigate('/buildings')
    } catch (err) {
      handleApiError(err)
    } finally {
      setLoading(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} className="flex flex-col gap-6">
      <section className="flex flex-col gap-4">
        <h2 className="text-[13px] font-semibold uppercase tracking-wide text-text-muted">
          기본 정보
        </h2>

        <label className="flex flex-col gap-1">
          <span className="text-[12px] font-semibold text-text-secondary">건물명 *</span>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="예: 한빛아파트 101동"
            className="rounded border border-border-default bg-surface-raised px-3 py-2 text-[13px] text-text-primary placeholder:text-text-muted focus:border-action-primary focus:outline-none"
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-[12px] font-semibold text-text-secondary">주소 *</span>
          <input
            type="text"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            placeholder="예: 서울특별시 강남구 ..."
            className="rounded border border-border-default bg-surface-raised px-3 py-2 text-[13px] text-text-primary placeholder:text-text-muted focus:border-action-primary focus:outline-none"
          />
        </label>

        <label className="flex flex-col gap-1">
          <span className="text-[12px] font-semibold text-text-secondary">건물 코드 *</span>
          <input
            type="text"
            value={buildingCode}
            onChange={(e) => setBuildingCode(e.target.value.toUpperCase())}
            placeholder="예: A304"
            className="rounded border border-border-default bg-surface-raised px-3 py-2 text-[13px] font-mono text-text-primary placeholder:text-text-muted focus:border-action-primary focus:outline-none"
          />
          <span className="text-[11px] text-text-muted">
            세대 ID 생성에 사용됩니다 (예: HOME-A304-1201)
          </span>
        </label>
      </section>

      <section className="flex flex-col gap-4">
        <div className="flex items-center gap-3">
          <h2 className="text-[13px] font-semibold uppercase tracking-wide text-text-muted">
            층별 호실 수
          </h2>
          <div className="flex items-center gap-1.5">
            <span className="text-[12px] text-text-secondary">총</span>
            <input
              type="number"
              min={1}
              max={50}
              value={floorCount}
              onChange={(e) => handleFloorCountChange(Number(e.target.value))}
              className="w-14 rounded border border-border-default bg-surface-raised px-2 py-1 text-center text-[13px] text-text-primary focus:border-action-primary focus:outline-none"
            />
            <span className="text-[12px] text-text-secondary">층</span>
          </div>
        </div>

        <div className="max-h-72 overflow-y-auto rounded border border-border-subtle bg-surface-base">
          <table className="w-full text-[12px]">
            <thead className="sticky top-0 bg-surface-panel">
              <tr className="border-b border-border-subtle">
                <th className="px-3 py-2 text-left font-semibold text-text-secondary">층</th>
                <th className="px-3 py-2 text-left font-semibold text-text-secondary">호실 수</th>
              </tr>
            </thead>
            <tbody>
              {floors.map((f, i) => (
                <tr key={f.floorNumber} className="border-b border-border-subtle last:border-0">
                  <td className="px-3 py-1.5 text-text-secondary">{f.floorNumber}층</td>
                  <td className="px-3 py-1.5">
                    <input
                      type="number"
                      min={1}
                      max={30}
                      value={f.homeCount}
                      onChange={(e) => updateFloor(i, 'homeCount', Number(e.target.value))}
                      className="w-16 rounded border border-border-default bg-surface-raised px-2 py-0.5 text-center text-[12px] text-text-primary focus:border-action-primary focus:outline-none"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <p className="text-[12px] text-text-muted">
          총 세대 수:{' '}
          <strong className="text-text-primary">
            {floors.reduce((acc, f) => acc + f.homeCount, 0)}
          </strong>
          세대
        </p>
      </section>

      <div className="flex justify-end gap-2 border-t border-border-subtle pt-4">
        <button
          type="button"
          onClick={() => navigate('/buildings')}
          disabled={loading}
          className="rounded border border-border-default bg-surface-base px-4 py-2 text-[13px] text-text-secondary transition hover:bg-surface-raised disabled:opacity-50"
        >
          취소
        </button>
        <button
          type="submit"
          disabled={loading}
          className="rounded bg-action-primary px-5 py-2 text-[13px] font-semibold text-white transition hover:opacity-80 disabled:opacity-50"
        >
          {loading ? '등록 중…' : '건물 등록'}
        </button>
      </div>
    </form>
  )
}
