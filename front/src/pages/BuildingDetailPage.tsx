import { useParams, Navigate } from 'react-router-dom'
import { BuildingDetail } from '@/features/building-detail'

export default function BuildingDetailPage() {
  const { buildingId } = useParams<{ buildingId: string }>()
  const id = Number(buildingId)

  if (!buildingId || isNaN(id)) return <Navigate to="/" replace />

  return <BuildingDetail buildingId={id} />
}
