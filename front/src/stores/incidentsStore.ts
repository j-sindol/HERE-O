import { create } from 'zustand'
import type { Incident } from '@/types/incident'

type IncidentsState = {
  items: Incident[]
  loaded: boolean
  setSnapshot: (items: Incident[]) => void
  removeById: (incidentId: number) => void
  reset: () => void
}

export const useIncidentsStore = create<IncidentsState>((set) => ({
  items: [],
  loaded: false,
  setSnapshot: (items) => set({ items, loaded: true }),
  removeById: (incidentId) =>
    set((state) => ({ items: state.items.filter((i) => i.incidentId !== incidentId) })),
  reset: () => set({ items: [], loaded: false }),
}))
