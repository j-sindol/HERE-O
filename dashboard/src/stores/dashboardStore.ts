import { create } from 'zustand'
import type { ModulePlacement } from '../constants/spatialLayout'
import {
  getDisasterOccupantsMock,
  getDisasterRoomsMock,
  getDisasterSensorNodesMock,
  getInitialDisasterTimelineMock,
  getNormalOccupantsMock,
  getNormalRoomsMock,
  getNormalSensorNodesMock,
  getNormalTimelineMock,
} from '../mocks/dashboardMockSnapshots'

export type RoomVerdict = 'clear' | 'not_clear' | 'unknown'
export type SensorStatus = 'alive' | 'dead'

export interface SensorTelemetry {
  rssiDbm: number
  batteryPct: number | null
  packetHealth: number
  residualScore: number
  fingerprintDistance: number
  lastSeenSec: number
}

export interface SensorNode extends ModulePlacement {
  status: SensorStatus
  telemetry: SensorTelemetry
}

export interface OccupantPosition {
  id: number
  label: string
  x: number
  z: number
  likelihood: number
  status: string
  room: string
}

export interface TimelineEvent {
  id: number
  time: string
  desc: string
  dotColor: string
  textColor: string
}

export interface RoomState {
  id: string
  name: string
  verdict: RoomVerdict
  modules: { alive: number; total: number }
  info: string[]
}

export type SensorNodePatch = Partial<Omit<SensorNode, 'telemetry'>> & {
  telemetry?: Partial<SensorTelemetry>
}

export interface DashboardState {
  mode: 'normal' | 'disaster' | 'drill'
  elapsedSeconds: number
  rooms: RoomState[]
  sensorNodes: SensorNode[]
  occupants: OccupantPosition[]
  timeline: TimelineEvent[]
  moduleAlive: number
  moduleTotal: number
  weakestRssiDbm: number
  focusedRoom: string | null

  setMode: (mode: 'normal' | 'disaster' | 'drill') => void
  setElapsed: (s: number) => void
  hydrateDisasterScenario: () => void
  updateRoom: (id: string, patch: Partial<RoomState>) => void
  setOccupants: (occupants: OccupantPosition[]) => void
  updateOccupant: (id: number, patch: Partial<OccupantPosition>) => void
  updateSensorNode: (id: string, patch: SensorNodePatch) => void
  updateSensorNodes: (updates: Array<{ id: string; patch: SensorNodePatch }>) => void
  addTimeline: (event: Omit<TimelineEvent, 'id'>) => void
  setFocusedRoom: (roomId: string | null) => void
  resetDisaster: () => void
}

function summarizeSensorNodes(baseRooms: RoomState[], sensorNodes: SensorNode[]) {
  const rooms = baseRooms.map((room) => {
    const roomSensors = sensorNodes.filter((sensor) => sensor.room === room.id)
    const aliveSensors = roomSensors.filter((sensor) => sensor.status !== 'dead')

    return {
      ...room,
      modules: {
        alive: aliveSensors.length,
        total: roomSensors.length,
      },
    }
  })

  const aliveSensors = sensorNodes.filter((sensor) => sensor.status !== 'dead')

  return {
    rooms,
    moduleAlive: aliveSensors.length,
    moduleTotal: sensorNodes.length,
    weakestRssiDbm: aliveSensors.length > 0
      ? Math.min(...aliveSensors.map((sensor) => sensor.telemetry.rssiDbm))
      : -99,
  }
}

function applySensorState(baseRooms: RoomState[], sensorNodes: SensorNode[]) {
  const summary = summarizeSensorNodes(baseRooms, sensorNodes)

  return {
    sensorNodes,
    rooms: summary.rooms,
    moduleAlive: summary.moduleAlive,
    moduleTotal: summary.moduleTotal,
    weakestRssiDbm: summary.weakestRssiDbm,
  }
}

function updateSensorCollection(sensorNodes: SensorNode[], updates: Array<{ id: string; patch: SensorNodePatch }>) {
  return sensorNodes.map((sensor) => {
    const update = updates.find((entry) => entry.id === sensor.id)

    if (!update) {
      return sensor
    }

    return {
      ...sensor,
      ...update.patch,
      telemetry: {
        ...sensor.telemetry,
        ...update.patch.telemetry,
      },
    }
  })
}

let timelineCounter = 5

const normalSnapshot = applySensorState(getNormalRoomsMock(), getNormalSensorNodesMock())

export const useDashboardStore = create<DashboardState>((set) => ({
  mode: 'normal',
  elapsedSeconds: 0,
  rooms: normalSnapshot.rooms,
  sensorNodes: normalSnapshot.sensorNodes,
  occupants: getNormalOccupantsMock(),
  timeline: getNormalTimelineMock(),
  moduleAlive: normalSnapshot.moduleAlive,
  moduleTotal: normalSnapshot.moduleTotal,
  weakestRssiDbm: normalSnapshot.weakestRssiDbm,
  focusedRoom: null,

  setMode: (mode) => set({ mode }),
  setElapsed: (s) => set({ elapsedSeconds: s }),

  hydrateDisasterScenario: () => {
    timelineCounter = 5
    const snapshot = applySensorState(getDisasterRoomsMock(), getDisasterSensorNodesMock())

      set({
        elapsedSeconds: 0,
        ...snapshot,
        occupants: getDisasterOccupantsMock(),
        timeline: getInitialDisasterTimelineMock(),
        focusedRoom: null,
      })
    },

  updateRoom: (id, patch) =>
    set((state) => {
      const restPatch = Object.fromEntries(Object.entries(patch).filter(([key]) => key !== 'modules')) as Partial<RoomState>
      const rooms = state.rooms.map((room) => (room.id === id ? { ...room, ...restPatch } : room))
      const snapshot = summarizeSensorNodes(rooms, state.sensorNodes)

      return {
        rooms: snapshot.rooms,
        moduleAlive: snapshot.moduleAlive,
        moduleTotal: snapshot.moduleTotal,
        weakestRssiDbm: snapshot.weakestRssiDbm,
      }
    }),

  setOccupants: (occupants) => set({ occupants }),

  updateOccupant: (id, patch) =>
    set((state) => ({
      occupants: state.occupants.map((occupant) => (occupant.id === id ? { ...occupant, ...patch } : occupant)),
    })),

  updateSensorNode: (id, patch) =>
    set((state) => {
      const sensorNodes = updateSensorCollection(state.sensorNodes, [{ id, patch }])
      const snapshot = summarizeSensorNodes(state.rooms, sensorNodes)

      return {
        sensorNodes,
        rooms: snapshot.rooms,
        moduleAlive: snapshot.moduleAlive,
        moduleTotal: snapshot.moduleTotal,
        weakestRssiDbm: snapshot.weakestRssiDbm,
      }
    }),

  updateSensorNodes: (updates) =>
    set((state) => {
      const sensorNodes = updateSensorCollection(state.sensorNodes, updates)
      const snapshot = summarizeSensorNodes(state.rooms, sensorNodes)

      return {
        sensorNodes,
        rooms: snapshot.rooms,
        moduleAlive: snapshot.moduleAlive,
        moduleTotal: snapshot.moduleTotal,
        weakestRssiDbm: snapshot.weakestRssiDbm,
      }
    }),

  addTimeline: (event) =>
    set((state) => ({
      timeline: [...state.timeline, { ...event, id: timelineCounter++ }],
    })),

  setFocusedRoom: (roomId) => set({ focusedRoom: roomId }),

  resetDisaster: () => {
    timelineCounter = 5
    const snapshot = applySensorState(getNormalRoomsMock(), getNormalSensorNodesMock())

    set({
      mode: 'normal',
      elapsedSeconds: 0,
      ...snapshot,
      occupants: getNormalOccupantsMock(),
      timeline: getNormalTimelineMock(),
      focusedRoom: null,
    })
  },
}))
