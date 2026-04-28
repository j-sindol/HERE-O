import { useEffect, useRef, useState } from 'react'
import { getFloorPlan } from '../api/getFloorPlan'
import type { OcrStatus } from '@/types/floorPlan'

const POLL_INTERVAL_MS = 5_000
const MAX_POLL_MS = 60_000

type Result = {
  ocrStatus: OcrStatus | null
  isPolling: boolean
  timedOut: boolean
}

export function useOcrPolling(floorPlanId: number | null): Result {
  const [ocrStatus, setOcrStatus] = useState<OcrStatus | null>(null)
  const [isPolling, setIsPolling] = useState(false)
  const [timedOut, setTimedOut] = useState(false)
  const startRef = useRef<number>(0)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (!floorPlanId) return

    const id = floorPlanId
    startRef.current = Date.now()

    async function poll() {
      try {
        const plan = await getFloorPlan(id)
        setOcrStatus(plan.ocrStatus)

        if (plan.ocrStatus === 'DONE' || plan.ocrStatus === 'FAILED') {
          setIsPolling(false)
          return
        }

        if (Date.now() - startRef.current >= MAX_POLL_MS) {
          setIsPolling(false)
          setTimedOut(true)
          return
        }

        timerRef.current = setTimeout(poll, POLL_INTERVAL_MS)
      } catch {
        setIsPolling(false)
      }
    }

    // Initialize state and start polling inside an async callback to avoid
    // synchronous setState in effect body
    void (async () => {
      setOcrStatus('PROCESSING')
      setIsPolling(true)
      setTimedOut(false)
      await poll()
    })()

    return () => {
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [floorPlanId])

  // Derive null values when no floorPlanId (avoids stale state exposure)
  return {
    ocrStatus: floorPlanId ? ocrStatus : null,
    isPolling: floorPlanId ? isPolling : false,
    timedOut: floorPlanId ? timedOut : false,
  }
}
