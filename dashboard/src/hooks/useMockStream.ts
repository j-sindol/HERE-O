import { useEffect, useRef } from 'react'
import { DISASTER_SCENARIO_STEPS } from '../mocks/disasterScenario'
import { useDashboardStore } from '../stores/dashboardStore'

/**
 * Mock simulation engine — drives the disaster scenario with
 * occupant movement, sensor degradation, timeline events, and verdict changes.
 */
export function useMockStream() {
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const startRef = useRef<number>(0)
  const firedRef = useRef<Set<number>>(new Set())

  const mode = useDashboardStore((state) => state.mode)
  const setElapsed = useDashboardStore((state) => state.setElapsed)
  const hydrateDisasterScenario = useDashboardStore((state) => state.hydrateDisasterScenario)
  const updateRoom = useDashboardStore((state) => state.updateRoom)
  const updateOccupant = useDashboardStore((state) => state.updateOccupant)
  const updateSensorNodes = useDashboardStore((state) => state.updateSensorNodes)
  const addTimeline = useDashboardStore((state) => state.addTimeline)

  useEffect(() => {
    if (mode !== 'disaster') {
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
        intervalRef.current = null
      }
      return
    }

    if (intervalRef.current) {
      clearInterval(intervalRef.current)
    }

    hydrateDisasterScenario()
    startRef.current = performance.now()
    firedRef.current = new Set()

    intervalRef.current = setInterval(() => {
      const elapsed = Math.floor((performance.now() - startRef.current) / 1000)
      setElapsed(elapsed)

      for (const step of DISASTER_SCENARIO_STEPS) {
        if (elapsed >= step.atSec && !firedRef.current.has(step.atSec)) {
          firedRef.current.add(step.atSec)

          step.timeline?.forEach((event) => addTimeline(event))
          step.occupantUpdates?.forEach((update) => updateOccupant(update.id, update.patch))
          step.roomUpdates?.forEach((update) => updateRoom(update.id, update.patch))

          if (step.sensorUpdates?.length) {
            updateSensorNodes(step.sensorUpdates)
          }
        }
      }
    }, 1000)

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current)
        intervalRef.current = null
      }
    }
  }, [addTimeline, hydrateDisasterScenario, mode, setElapsed, updateOccupant, updateRoom, updateSensorNodes])
}
