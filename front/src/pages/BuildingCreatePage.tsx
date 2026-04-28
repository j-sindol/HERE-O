import { BuildingCreateForm } from '@/features/building-install'

export default function BuildingCreatePage() {
  return (
    <div className="mx-auto w-full max-w-xl px-4 py-6">
      <h1 className="mb-6 text-[18px] font-bold text-text-primary">건물 등록</h1>
      <BuildingCreateForm />
    </div>
  )
}
