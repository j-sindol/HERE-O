import { Link } from 'react-router-dom'
import { BuildingList } from '@/features/building-install'

export default function BuildingsListPage() {
  return (
    <div className="mx-auto w-full max-w-2xl px-4 py-6">
      <div className="mb-6 flex items-center justify-between">
        <h1 className="text-[18px] font-bold text-text-primary">건물 관리</h1>
        <Link
          to="/buildings/new"
          className="rounded bg-action-primary px-4 py-2 text-[13px] font-semibold text-white transition hover:opacity-80"
        >
          + 건물 등록
        </Link>
      </div>

      <BuildingList />
    </div>
  )
}
