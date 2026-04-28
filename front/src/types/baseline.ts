import type { IsoDateTime } from '@/types/api'

export type BaselineStatus = 'ACTIVE' | 'INACTIVE'

export type BaselineTriggerReason = 'INSTALL' | 'MANUAL_RECALIBRATION'

export type Baseline = {
  homeId: string
  baselineVersion: number
  calibratedAt: IsoDateTime
  nLinks: number
  nSubcarriers: number
  nModes: number
  varianceExplained: number
  status: BaselineStatus
}

export type BaselineHistoryItem = {
  baselineVersion: number
  calibratedAt: IsoDateTime
  varianceExplained: number
  status: BaselineStatus
  triggerReason: BaselineTriggerReason
}

export type BaselineTriggerResponse = {
  homeId: string
  sessionId: string
  triggeredAt: IsoDateTime
}
