import { apiClient } from '@/lib/apiClient'
import type { BuildingDetail } from '@/types/building'
import { normalizePolygonJson } from '@/types/floorPlan'

export async function getBuildingDetail(buildingId: number): Promise<BuildingDetail> {
  const res = await apiClient.get<BuildingDetail>(`/buildings/${buildingId}`)
  const data = res.data

  // GPU OCR 형식 → FE 렌더링 형식으로 정규화
  for (const entry of Object.values(data.floorPlans)) {
    entry.polygonJson = normalizePolygonJson(entry.polygonJson)
  }
  for (const entry of Object.values(data.homePlans)) {
    entry.polygonJson = normalizePolygonJson(entry.polygonJson)
  }

  return data
}
