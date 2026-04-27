import { useEffect } from 'react'
import { getActiveIncidents } from '@/features/admin-main/api/getActiveIncidents'
import { useIncidentsStore } from '@/stores/incidentsStore'
import { handleApiError } from '@/lib/handleApiError'

export function useActiveIncidents() {
  const setSnapshot = useIncidentsStore((s) => s.setSnapshot)

  useEffect(() => {
    getActiveIncidents()
      .then((data) => setSnapshot(data.items))
      .catch(handleApiError)
  }, [setSnapshot])
}
