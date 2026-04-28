import { create } from 'zustand'
import type { Building } from '@/types/building'

type BuildingsState = {
  items: Building[]
  totalPages: number
  totalElements: number
  page: number
  query: string
  loaded: boolean
  setResult: (items: Building[], totalPages: number, totalElements: number, page: number) => void
  setQuery: (query: string) => void
  setPage: (page: number) => void
  removeBuilding: (buildingId: number) => void
  reset: () => void
}

export const useBuildingsStore = create<BuildingsState>((set) => ({
  items: [],
  totalPages: 0,
  totalElements: 0,
  page: 0,
  query: '',
  loaded: false,
  setResult: (items, totalPages, totalElements, page) =>
    set({ items, totalPages, totalElements, page, loaded: true }),
  setQuery: (query) => set({ query, page: 0, loaded: false }),
  setPage: (page) => set({ page }),
  removeBuilding: (buildingId) =>
    set((s) => ({ items: s.items.filter((b) => b.buildingId !== buildingId) })),
  reset: () =>
    set({ items: [], totalPages: 0, totalElements: 0, page: 0, query: '', loaded: false }),
}))
