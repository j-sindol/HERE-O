import disasterStreamFrames from './fixtures/ws/disasterStreamFrames.json'

export interface DisasterScenarioStep {
  atSec: number
  timeline?: Array<{
    time: string
    desc: string
    dotColor: string
    textColor: string
  }>
  occupantUpdates?: Array<{
    id: number
    patch: {
      x?: number
      z?: number
      likelihood?: number
      status?: string
      room?: string
    }
  }>
  roomUpdates?: Array<{
    id: string
    patch: {
      verdict?: 'clear' | 'not_clear' | 'unknown'
      info?: string[]
    }
  }>
  sensorUpdates?: Array<{
    id: string
    patch: {
      status?: 'alive' | 'dead'
      telemetry?: {
        rssiDbm?: number
        batteryPct?: number | null
        packetHealth?: number
        residualScore?: number
        fingerprintDistance?: number
        lastSeenSec?: number
      }
    }
  }>
}

type DisasterStreamFrameFixture = {
  at_sec: number
  events?: Array<{
    time: string
    desc: string
    dotColor: string
    textColor: string
  }>
  occupant_updates?: Array<{
    id: number
    patch: {
      x?: number
      z?: number
      likelihood?: number
      status?: string
      room?: string
    }
  }>
  room_updates?: Array<{
    id: string
    patch: {
      verdict?: 'clear' | 'not_clear' | 'unknown'
      info?: string[]
    }
  }>
  sensor_updates?: Array<{
    id: string
    patch: {
      status?: 'alive' | 'dead'
      telemetry?: {
        rssiDbm?: number
        batteryPct?: number | null
        packetHealth?: number
        residualScore?: number
        fingerprintDistance?: number
        lastSeenSec?: number
      }
    }
  }>
}

export const DISASTER_SCENARIO_STEPS: DisasterScenarioStep[] = (disasterStreamFrames as DisasterStreamFrameFixture[]).map((frame) => ({
  atSec: frame.at_sec,
  timeline: frame.events,
  occupantUpdates: frame.occupant_updates,
  roomUpdates: frame.room_updates,
  sensorUpdates: frame.sensor_updates,
}))
