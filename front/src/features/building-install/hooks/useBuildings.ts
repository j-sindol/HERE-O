import { useEffect, useRef } from 'react'
import { getBuildings } from '@/features/building-install/api/getBuildings'
import { useBuildingsStore } from '@/stores/buildingsStore'
import { handleApiError } from '@/lib/handleApiError'

export function useBuildings() {
  const { query, page, setResult } = useBuildingsStore()
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => {
      getBuildings({ query: query || undefined, page })
        .then((data) => setResult(data.items, data.totalPages, data.totalElements, data.page))
        .catch(handleApiError)
    }, 300)

    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current)
    }
  }, [query, page, setResult])
}
