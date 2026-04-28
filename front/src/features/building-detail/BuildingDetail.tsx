import { useState } from 'react'
import { useBuildingDetailStore } from '@/stores/buildingDetailStore'
import { useBuildingDetail } from './hooks/useBuildingDetail'
import { useBuildingLiveTopic } from './hooks/useBuildingLiveTopic'
import { FloorPlanCanvas, type ZoneStatus } from './components/FloorPlanCanvas'
import { LiveHomeCard } from './components/LiveHomeCard'
import type { BuildingDetail as BuildingDetailType, Floor, Home } from '@/types/building'
import type { IncidentMode, LiveStatus } from '@/types/incident'

type Props = {
  buildingId: number
}

const MODE_LABEL: Record<IncidentMode, string> = {
  FIRE: '화재',
  RESCUE: '구조',
}

const MODE_CLASS: Record<IncidentMode, string> = {
  FIRE: 'bg-status-fire text-white',
  RESCUE: 'bg-status-critical text-white',
}

export function BuildingDetail({ buildingId }: Props) {
  useBuildingDetail(buildingId)

  const detail = useBuildingDetailStore((s) => s.detail)
  const isMonitoring = detail?.activeIncident != null

  useBuildingLiveTopic(buildingId, isMonitoring)

  if (!detail) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <span className="text-sm text-text-muted">불러오는 중…</span>
      </div>
    )
  }

  const { activeIncident } = detail

  return (
    <div className="flex flex-1 flex-col p-6">
      {/* Header */}
      <div className="mb-6 flex items-start gap-3">
        <div className="flex flex-1 flex-col gap-0.5">
          <h2 className="text-xl font-semibold text-text-primary">{detail.name}</h2>
          <span className="text-sm text-text-secondary">{detail.address}</span>
          <span className="text-[12px] text-text-muted">코드: {detail.buildingCode}</span>
        </div>
        {activeIncident ? (
          <span
            className={`flex-shrink-0 rounded px-2.5 py-1 text-[12px] font-bold tracking-wide ${MODE_CLASS[activeIncident.mode]}`}
          >
            {MODE_LABEL[activeIncident.mode]} 감시 중
          </span>
        ) : (
          <span className="flex-shrink-0 rounded border border-border-default px-2.5 py-1 text-[12px] font-medium text-text-secondary">
            설치 모드
          </span>
        )}
      </div>

      {isMonitoring ? (
        <MonitoringView detail={detail} mode={activeIncident!.mode} />
      ) : (
        <InstallPlaceholder />
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Monitoring view
// ---------------------------------------------------------------------------
type MonitoringViewProps = {
  detail: BuildingDetailType
  mode: IncidentMode
}

function MonitoringView({ detail, mode }: MonitoringViewProps) {
  const [selectedFloor, setSelectedFloor] = useState<number>(detail.floors[0]?.floorNumber ?? 0)
  const [selectedHomeId, setSelectedHomeId] = useState<string | null>(null)

  const floor = detail.floors.find((f) => f.floorNumber === selectedFloor) ?? detail.floors[0]

  return (
    <div className="flex flex-1 flex-col gap-4">
      {/* Floor tabs */}
      <div className="flex flex-wrap gap-1">
        {[...detail.floors]
          .sort((a, b) => b.floorNumber - a.floorNumber)
          .map((f) => (
            <button
              key={f.floorNumber}
              type="button"
              onClick={() => {
                setSelectedFloor(f.floorNumber)
                setSelectedHomeId(null)
              }}
              className={`rounded px-3 py-1 text-[12px] font-semibold transition ${
                f.floorNumber === selectedFloor
                  ? 'bg-action-secondary/15 text-action-secondary'
                  : 'text-text-muted hover:text-text-secondary'
              }`}
            >
              {f.floorNumber}층
            </button>
          ))}
      </div>

      {floor && (
        <FloorView
          floor={floor}
          detail={detail}
          mode={mode}
          selectedHomeId={selectedHomeId}
          onSelectHome={setSelectedHomeId}
        />
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Single floor view: FLOOR canvas (left) + home detail panel (right)
// ---------------------------------------------------------------------------
type FloorViewProps = {
  floor: Floor
  detail: BuildingDetailType
  mode: IncidentMode
  selectedHomeId: string | null
  onSelectHome: (homeId: string | null) => void
}

function FloorView({ floor, detail, mode, selectedHomeId, onSelectHome }: FloorViewProps) {
  const floorPlan = floor.floorPlanRef ? detail.floorPlans[floor.floorPlanRef] : null

  const zoneStatuses: ZoneStatus[] = floor.homes
    .filter((h) => h.floorPlanZoneId && h.liveState)
    .map((h) => ({
      zoneId: h.floorPlanZoneId!,
      status: (h.liveState?.status ?? 'UNKNOWN') as LiveStatus,
    }))

  const homeByZone = new Map(floor.homes.map((h) => [h.floorPlanZoneId, h]))
  const selectedHome = floor.homes.find((h) => h.homeId === selectedHomeId) ?? null
  const homePlan = selectedHome?.homePlanRef ? detail.homePlans[selectedHome.homePlanRef] : null

  function handleZoneClick(zoneId: string) {
    const home = homeByZone.get(zoneId)
    if (!home) return
    onSelectHome(home.homeId === selectedHomeId ? null : home.homeId)
  }

  return (
    <div className="flex flex-1 gap-4">
      {/* FLOOR plan canvas or home card grid */}
      <div className="flex flex-1 flex-col gap-3">
        {floorPlan ? (
          <div className="relative aspect-video w-full overflow-hidden rounded-lg border border-border-subtle">
            <FloorPlanCanvas
              polygonJson={floorPlan.polygonJson}
              zoneStatuses={zoneStatuses}
              selectedZoneId={selectedHome?.floorPlanZoneId ?? null}
              onZoneClick={handleZoneClick}
            />
          </div>
        ) : null}

        {/* Home card grid (always shown as fallback / supplemental) */}
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {floor.homes.map((home) => (
            <button
              key={home.homeId}
              type="button"
              onClick={() => onSelectHome(home.homeId === selectedHomeId ? null : home.homeId)}
              className={`rounded-lg border text-left transition ${
                home.homeId === selectedHomeId
                  ? 'border-action-secondary/60 ring-1 ring-action-secondary/30'
                  : 'border-transparent hover:border-border-default'
              }`}
            >
              <LiveHomeCard home={home} mode={mode} />
            </button>
          ))}
        </div>
      </div>

      {/* HOME plan detail panel */}
      {selectedHome && <HomePlanPanel home={selectedHome} homePlan={homePlan?.polygonJson} />}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Home plan detail panel (shown when a home is selected)
// ---------------------------------------------------------------------------
type HomePlanPanelProps = {
  home: Home
  homePlan: unknown
}

function HomePlanPanel({ home, homePlan }: HomePlanPanelProps) {
  return (
    <div className="flex w-72 flex-shrink-0 flex-col gap-3 rounded-lg border border-border-default bg-surface-raised p-4">
      <div className="flex items-center justify-between">
        <span className="text-[14px] font-semibold text-text-primary">{home.homeNumber}</span>
        {home.liveState && (
          <span className="text-[12px] text-text-secondary">{home.liveState.tmp.toFixed(1)}°C</span>
        )}
      </div>

      {/* HOME plan canvas */}
      {homePlan ? (
        <div className="aspect-square w-full overflow-hidden rounded border border-border-subtle">
          <FloorPlanCanvas polygonJson={homePlan} liveState={home.liveState} />
        </div>
      ) : (
        <div className="flex aspect-square w-full items-center justify-center rounded border border-border-subtle text-[12px] text-text-muted">
          도면 미등록
        </div>
      )}

      {/* Live stats */}
      {home.liveState && (
        <div className="flex flex-col gap-1 text-[12px] text-text-secondary">
          <span>
            인원 <strong className="text-text-primary">{home.liveState.personCount}</strong>명
          </span>
          <span>ESP {home.liveState.aliveEspNodes.length}개 활성</span>
        </div>
      )}
    </div>
  )
}

function InstallPlaceholder() {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-2 py-20">
      <span className="text-[13px] text-text-secondary">설치 모드 — 도면·기기 등록 화면</span>
      <span className="text-[12px] text-text-muted">(Epic 4에서 구현 예정)</span>
    </div>
  )
}
