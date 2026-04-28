import { BuildingCard } from '@/features/building-install/components/BuildingCard'
import { useBuildingsStore } from '@/stores/buildingsStore'
import { useBuildings } from '@/features/building-install/hooks/useBuildings'

export function BuildingList() {
  useBuildings()

  const { items, query, page, totalPages, totalElements, loaded, setQuery, setPage } =
    useBuildingsStore()

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-2">
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="건물명 또는 주소로 검색"
          className="flex-1 rounded border border-border-default bg-surface-raised px-3 py-2 text-[13px] text-text-primary placeholder:text-text-muted focus:border-action-primary focus:outline-none"
        />
      </div>

      {loaded && <p className="text-[12px] text-text-muted">총 {totalElements}개 건물</p>}

      {items.length === 0 && loaded ? (
        <div className="flex flex-col items-center gap-2 py-16 text-text-muted">
          <span className="text-[32px]">🏢</span>
          <span className="text-[13px]">
            {query ? '검색 결과가 없습니다.' : '등록된 건물이 없습니다.'}
          </span>
        </div>
      ) : (
        <div className="flex flex-col gap-2">
          {items.map((b) => (
            <BuildingCard key={b.buildingId} building={b} />
          ))}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex justify-center gap-1">
          {Array.from({ length: totalPages }, (_, i) => (
            <button
              key={i}
              type="button"
              onClick={() => setPage(i)}
              className={`rounded px-3 py-1 text-[12px] transition ${
                page === i
                  ? 'bg-action-primary font-semibold text-white'
                  : 'border border-border-default bg-surface-base text-text-secondary hover:bg-surface-raised'
              }`}
            >
              {i + 1}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
