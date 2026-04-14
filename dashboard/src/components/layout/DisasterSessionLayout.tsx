import { useEffect } from 'react'
import { Outlet } from 'react-router-dom'
import { useMockStream } from '../../hooks/useMockStream'
import { useDashboardStore } from '../../stores/dashboardStore'

export default function DisasterSessionLayout() {
  const setMode = useDashboardStore((state) => state.setMode)

  useMockStream()

  useEffect(() => {
    setMode('disaster')

    return () => {
      setMode('normal')
    }
  }, [setMode])

  return <Outlet />
}
