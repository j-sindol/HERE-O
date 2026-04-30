import { useState } from 'react'

type RenderMode = '2d' | '3d'
const STORAGE_KEY = 'floorPlanRenderMode'

export function useRenderMode() {
  const [mode, setMode] = useState<RenderMode>(
    () => (localStorage.getItem(STORAGE_KEY) as RenderMode | null) ?? '3d',
  )

  function toggle() {
    const next: RenderMode = mode === '3d' ? '2d' : '3d'
    localStorage.setItem(STORAGE_KEY, next)
    setMode(next)
  }

  return { mode, toggle }
}
