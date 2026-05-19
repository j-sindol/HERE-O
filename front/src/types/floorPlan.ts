import type { IsoDateTime } from '@/types/api'

export type FloorPlanCategory = 'FLOOR' | 'HOME'

export type OcrStatus = 'PENDING_UPLOAD' | 'PROCESSING' | 'DONE' | 'FAILED'

export type FloorPlanRef = string

export type PolygonZone = {
  id: string
  label: string
  points: [number, number][]
}

export type FloorPlanPolygonShape = {
  width: number
  height: number
  zones: PolygonZone[]
}

/** OCR 결과로 생성되는 도면 polygon JSON. OCR 미완료 또는 실패 시 null. */
export type FloorPlanPolygonJson = FloorPlanPolygonShape | null

/** GPU OCR 결과 원본 형식 → FE 렌더링 형식으로 변환 */
export function normalizePolygonJson(raw: unknown): FloorPlanPolygonShape | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>

  // 이미 FE 형식인 경우 (width, height, zones)
  if (typeof r.width === 'number' && typeof r.height === 'number' && Array.isArray(r.zones)) {
    return raw as FloorPlanPolygonShape
  }

  // GPU 형식: { original_shape: [H, W, C], regions: [...] }
  if (Array.isArray(r.original_shape) && Array.isArray(r.regions)) {
    const shape = r.original_shape as number[]
    const pxW = shape[1] ?? 1

    // 픽셀 → 미터 단위로 정규화 (Three.js 카메라 스케일 맞춤, 목 데이터 기준 ~20m)
    const scale = 20 / pxW

    const zones: PolygonZone[] = []
    for (const region of r.regions as Record<string, unknown>[]) {
      const regionId = (region.region_id as string) ?? ''
      const polygons = region.polygons as Record<string, unknown[]> | undefined
      if (!polygons) continue

      // SPA(공간 영역) 우선, STR(구조체: 벽·문·창) 제외
      const spaList = (polygons.SPA ?? []) as Record<string, unknown>[]
      spaList.forEach((p, i) => {
        const rawPoints = (p.points ?? []) as [number, number][]
        zones.push({
          id: `${regionId}_${p.class_name ?? i}`,
          label: String(p.class_name ?? ''),
          points: rawPoints.map(([x, y]) => [x * scale, y * scale] as [number, number]),
        })
      })
    }

    if (zones.length === 0) return null

    // 실제 zone 범위로 offset 보정 → viewBox 여백 제거
    const allPts = zones.flatMap((z) => z.points)
    const minX = Math.min(...allPts.map(([x]) => x))
    const minY = Math.min(...allPts.map(([, y]) => y))
    const maxX = Math.max(...allPts.map(([x]) => x))
    const maxY = Math.max(...allPts.map(([, y]) => y))
    const normalizedZones = zones.map((z) => ({
      ...z,
      points: z.points.map(([x, y]) => [x - minX, y - minY] as [number, number]),
    }))

    return { width: maxX - minX, height: maxY - minY, zones: normalizedZones }
  }

  return null
}

export function isFloorPlanPolygon(v: FloorPlanPolygonJson): v is FloorPlanPolygonShape {
  if (v === null) return false
  if (typeof v !== 'object' || !Array.isArray(v.zones)) return false
  return (
    typeof v.width === 'number' &&
    typeof v.height === 'number' &&
    v.zones.every(
      (z) =>
        typeof z === 'object' && z !== null && typeof z.id === 'string' && Array.isArray(z.points),
    )
  )
}

export type FloorPlan = {
  floorPlanId: number
  buildingId: number
  category: FloorPlanCategory
  typeCode: string
  planRef: FloorPlanRef
  ocrStatus: OcrStatus
  s3ImageUrl: string | null
  polygonJson: FloorPlanPolygonJson
  /** Sprint 7: FLOOR pixel overlay 원본 PNG presigned URL + display overlay 합성 표시용 */
  displayOverlayUrl: string | null
  /** Sprint 7: hover/click 판정용 zone index PNG presigned URL (anti-aliasing 없음) */
  zoneIndexUrl: string | null
  /** Sprint 7: RGB(또는 정수 ID) → zoneId 매핑. JSON 키는 'r,g,b' 또는 정수 문자열 */
  zoneIndexMap: Record<string, string> | null
  createdAt: IsoDateTime
  updatedAt: IsoDateTime
}

export type PresignedUrlRequest = {
  buildingId: number
  category: FloorPlanCategory
  typeCode: string
  fileName: string
  contentType: string
}

export type PresignedUrlResponse = {
  floorPlanId: number
  planRef: FloorPlanRef
  presignedUrl: string
  s3Key: string
  expiresIn: number
}

export type CommitFloorPlanResponse = {
  floorPlanId: number
  planRef: FloorPlanRef
  ocrStatus: OcrStatus
}
