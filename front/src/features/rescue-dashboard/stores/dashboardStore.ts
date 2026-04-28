import { create } from 'zustand'
import { fetchBuildingData } from '../api/buildingApi'
import type { AlertData } from '../api/buildingApi'
import type { Building } from '../types'

type LoadStatus = 'idle' | 'loading' | 'success' | 'error'

type ViewMode =
  | { mode: 'building' }
  | { mode: 'floor'; floorId: number; selectedRoomId: string | null }
  | { mode: 'room'; floorId: number; roomId: string }

type DashboardStore = {
  // ── Remote data ───────────────────────────────────────────────────────────
  building: Building | null
  alerts: AlertData | null
  status: LoadStatus
  error: string | null
  loadBuilding: () => Promise<void>

  // ── Navigation ────────────────────────────────────────────────────────────
  view: ViewMode
  dispatched: Set<string>
  selectFloor: (floorId: number) => void
  selectRoom: (roomId: string) => void
  openRoomDetail: (roomId: string) => void
  openRoomFromBuilding: (floorId: number, roomId: string) => void
  goToBuilding: () => void
  dispatch: (roomId: string) => void
  goBack: () => void
}

export const useDashboardStore = create<DashboardStore>((set) => ({
  building: null,
  alerts: null,
  status: 'idle',
  error: null,

  loadBuilding: async () => {
    set({ status: 'loading', error: null })
    try {
      const data = await fetchBuildingData()
      set({ building: data.building, alerts: data.alerts, status: 'success' })
    } catch (e) {
      set({ status: 'error', error: e instanceof Error ? e.message : '데이터 로드 실패' })
    }
  },

  view: { mode: 'building' },
  dispatched: new Set(),

  selectFloor: (floorId) => set({ view: { mode: 'floor', floorId, selectedRoomId: null } }),

  selectRoom: (roomId) =>
    set((s) => {
      if (s.view.mode !== 'floor') return s
      return { view: { ...s.view, selectedRoomId: roomId } }
    }),

  openRoomDetail: (roomId) =>
    set((s) => {
      if (s.view.mode !== 'floor') return s
      return { view: { mode: 'room', floorId: s.view.floorId, roomId } }
    }),

  openRoomFromBuilding: (floorId, roomId) => set({ view: { mode: 'room', floorId, roomId } }),

  goToBuilding: () => set({ view: { mode: 'building' } }),

  dispatch: (roomId) =>
    set((s) => {
      const next = new Set(s.dispatched)
      next.add(roomId)
      return { dispatched: next }
    }),

  goBack: () =>
    set((s) => {
      if (s.view.mode === 'room') {
        return { view: { mode: 'floor', floorId: s.view.floorId, selectedRoomId: s.view.roomId } }
      }
      if (s.view.mode === 'floor') {
        return { view: { mode: 'building' } }
      }
      return s
    }),
}))
