import { create } from 'zustand'
import type { Incident } from '@/types/incident'

type IncidentsState = {
  items: Incident[]
  loaded: boolean
  setSnapshot: (items: Incident[]) => void
  reset: () => void
}

export const useIncidentsStore = create<IncidentsState>((set) => ({
  items: [],
  loaded: false,
  setSnapshot: (items) => set({ items, loaded: true }),
  reset: () => set({ items: [], loaded: false }),
}))
