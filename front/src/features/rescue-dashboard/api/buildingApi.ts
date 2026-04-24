import type { Building } from '../types'
import { BUILDING, BUILDING_ALERTS, FLOOR_ALERTS } from '../data/mockBuilding'

export type AlertData = {
  building: string[]
  floors: Record<number, string[]>
}

export type BuildingResponse = {
  building: Building
  alerts: AlertData
}

function sleep(ms: number) {
  return new Promise<void>((resolve) => setTimeout(resolve, ms))
}

// Replace this function's body to swap in a real API endpoint.
// e.g. const res = await fetch('/api/buildings/current'); return res.json()
export async function fetchBuildingData(): Promise<BuildingResponse> {
  await sleep(500)
  return {
    building: BUILDING,
    alerts: {
      building: BUILDING_ALERTS,
      floors: FLOOR_ALERTS,
    },
  }
}
