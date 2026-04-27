import type { IsoDateTime } from '@/types/api'

export type FloorPlanCategory = 'FLOOR' | 'HOME'

export type OcrStatus = 'PENDING_UPLOAD' | 'PROCESSING' | 'DONE' | 'FAILED'

export type FloorPlanRef = string

export type FloorPlanPolygonJson = unknown

export type FloorPlan = {
  floorPlanId: number
  buildingId: number
  category: FloorPlanCategory
  typeCode: string
  planRef: FloorPlanRef
  ocrStatus: OcrStatus
  s3ImageUrl: string | null
  polygonJson: FloorPlanPolygonJson | null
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
