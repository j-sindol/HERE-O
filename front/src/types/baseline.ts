import type { IsoDateTime } from '@/types/api'

export type BaselineStatus = 'ACTIVE' | 'SUPERSEDED' | 'FAILED'

export type BaselineTriggerReason = 'INSTALL' | 'MANUAL_RECALIBRATION'

export type Baseline = {
  homeId: string
  baselineVersion: number
  calibratedAt: IsoDateTime | null
  nLinks: number
  nSubcarriers: number
  nModes: number
  varianceExplained: number | null
  baselineEigenvalueCount: number | null
  status: BaselineStatus
}

export type BaselineHistoryItem = {
  baselineVersion: number
  calibratedAt: IsoDateTime | null
  varianceExplained: number | null
  status: BaselineStatus
  triggerReason: BaselineTriggerReason
}

export type BaselineTriggerResponse = {
  homeId: string
  sessionId: string
  triggeredAt: IsoDateTime
}
