import { create } from 'zustand'
import type { BuildingDetail } from '@/types/building'
import type { BuildingLiveHome } from '@/types/ws'

type BuildingDetailState = {
  detail: BuildingDetail | null
  setDetail: (detail: BuildingDetail | null) => void
  applyLiveSnapshot: (homes: BuildingLiveHome[]) => void
  reset: () => void
}

export const useBuildingDetailStore = create<BuildingDetailState>((set) => ({
  detail: null,
  setDetail: (detail) => set({ detail }),
  applyLiveSnapshot: (homes) =>
    set((state) => {
      if (!state.detail) return state
      const liveByHomeId = new Map(homes.map((h) => [h.homeId, h.liveState]))
      const nextFloors = state.detail.floors.map((floor) => ({
        ...floor,
        homes: floor.homes.map((home) =>
          liveByHomeId.has(home.homeId)
            ? { ...home, liveState: liveByHomeId.get(home.homeId) ?? null }
            : home,
        ),
      }))
      return { detail: { ...state.detail, floors: nextFloors } }
    }),
  reset: () => set({ detail: null }),
}))
