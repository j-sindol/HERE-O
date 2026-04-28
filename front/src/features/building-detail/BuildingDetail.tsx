import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useBuildingDetailStore } from '@/stores/buildingDetailStore'
import { useBuildingDetail } from './hooks/useBuildingDetail'
import { useBuildingLiveTopic } from './hooks/useBuildingLiveTopic'
import { FloorPlanCanvas, type ZoneStatus } from './components/FloorPlanCanvas'
import { LiveHomeCard } from './components/LiveHomeCard'
import { closeIncident } from './api/closeIncident'
import { handleApiError } from '@/lib/handleApiError'
import { FloorPlanUploadCard } from '@/features/floor-plan'
import type { BuildingDetail as BuildingDetailType, Floor, Home } from '@/types/building'
import type { FloorPlanCategory } from '@/types/floorPlan'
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
  const navigate = useNavigate()
  const { refresh } = useBuildingDetail(buildingId)

  const detail = useBuildingDetailStore((s) => s.detail)
  const reset = useBuildingDetailStore((s) => s.reset)
  const isMonitoring = detail?.activeIncident != null

  useBuildingLiveTopic(buildingId, isMonitoring)

  const [confirmClose, setConfirmClose] = useState(false)
  const [closing, setClosing] = useState(false)

  async function handleClose() {
    if (!detail?.activeIncident) return
    setClosing(true)
    try {
      await closeIncident(detail.activeIncident.incidentId)
      reset()
      navigate('/')
    } catch (err) {
      handleApiError(err)
      setClosing(false)
      setConfirmClose(false)
    }
  }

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
        <div className="flex flex-shrink-0 items-center gap-2">
          {activeIncident ? (
            <span
              className={`rounded px-2.5 py-1 text-[12px] font-bold tracking-wide ${MODE_CLASS[activeIncident.mode]}`}
            >
              {MODE_LABEL[activeIncident.mode]} 감시 중
            </span>
          ) : (
            <span className="rounded border border-border-default px-2.5 py-1 text-[12px] font-medium text-text-secondary">
              설치 모드
            </span>
          )}
          {activeIncident && !confirmClose && (
            <button
              type="button"
              onClick={() => setConfirmClose(true)}
              className="rounded border border-border-default px-2.5 py-1 text-[12px] font-medium text-text-secondary transition hover:border-status-fire/60 hover:text-status-fire"
            >
              상황 종료
            </button>
          )}
          {confirmClose && (
            <div className="flex items-center gap-1.5 rounded border border-status-fire/40 bg-surface-raised px-2.5 py-1">
              <span className="text-[12px] text-text-secondary">종료하시겠습니까?</span>
              <button
                type="button"
                onClick={handleClose}
                disabled={closing}
                className="rounded bg-status-fire px-2 py-0.5 text-[11px] font-bold text-white disabled:opacity-50"
              >
                {closing ? '처리 중…' : '확인'}
              </button>
              <button
                type="button"
                onClick={() => setConfirmClose(false)}
                disabled={closing}
                className="rounded px-2 py-0.5 text-[11px] text-text-muted hover:text-text-secondary disabled:opacity-50"
              >
                취소
              </button>
            </div>
          )}
        </div>
      </div>

      {isMonitoring ? (
        <MonitoringView detail={detail} mode={activeIncident!.mode} />
      ) : (
        <InstallView detail={detail} onRefresh={refresh} />
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Install view ([301])
// ---------------------------------------------------------------------------
type InstallViewProps = {
  detail: BuildingDetailType
  onRefresh: () => void
}

function InstallView({ detail, onRefresh }: InstallViewProps) {
  const [selectedFloor, setSelectedFloor] = useState<number>(detail.floors[0]?.floorNumber ?? 0)
  const [planCategory, setPlanCategory] = useState<FloorPlanCategory>('FLOOR')

  const floor = detail.floors.find((f) => f.floorNumber === selectedFloor) ?? detail.floors[0]

  const floorPlanEntries = Object.values(detail.floorPlans)
  const homePlanEntries = Object.values(detail.homePlans)
  const currentEntries = planCategory === 'FLOOR' ? floorPlanEntries : homePlanEntries

  return (
    <div className="flex flex-1 flex-col gap-8">
      {/* Section: Floor Plan Upload */}
      <section className="flex flex-col gap-3">
        <h3 className="text-[13px] font-semibold uppercase tracking-wide text-text-muted">
          도면 관리
        </h3>

        {/* Category tabs */}
        <div className="flex gap-0 border-b border-border-subtle">
          {(['FLOOR', 'HOME'] as const).map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setPlanCategory(cat)}
              className={`-mb-px border-b-2 px-4 py-1.5 text-[12px] font-semibold transition ${
                planCategory === cat
                  ? 'border-action-secondary text-action-secondary'
                  : 'border-transparent text-text-muted hover:text-text-secondary'
              }`}
            >
              {cat === 'FLOOR' ? '층 도면' : '집 도면'}
            </button>
          ))}
        </div>

        {/* Registered plan types */}
        {currentEntries.length > 0 && (
          <div className="flex flex-col gap-1">
            <span className="text-[11px] text-text-muted">등록된 타입</span>
            <div className="flex flex-wrap gap-2">
              {currentEntries.map((plan) => (
                <span
                  key={plan.floorPlanId}
                  className="rounded border border-border-subtle bg-surface-base px-2 py-0.5 font-mono text-[11px] text-text-secondary"
                >
                  {planCategory === 'FLOOR' ? 'FP' : 'HP'}-{detail.buildingId}-{plan.typeCode}
                </span>
              ))}
            </div>
          </div>
        )}

        <FloorPlanUploadCard
          buildingId={detail.buildingId}
          category={planCategory}
          label={`${planCategory === 'FLOOR' ? '층 도면' : '집 도면'} 업로드`}
          onUploaded={onRefresh}
        />
      </section>

      {/* Section: Floor-by-floor home status */}
      <section className="flex flex-col gap-3">
        <h3 className="text-[13px] font-semibold uppercase tracking-wide text-text-muted">
          층별 세대 현황
        </h3>

        {/* Floor tabs */}
        <div className="flex flex-wrap gap-1">
          {[...detail.floors]
            .sort((a, b) => b.floorNumber - a.floorNumber)
            .map((f) => (
              <button
                key={f.floorNumber}
                type="button"
                onClick={() => setSelectedFloor(f.floorNumber)}
                className={`flex items-center gap-1 rounded px-3 py-1 text-[12px] font-semibold transition ${
                  f.floorNumber === selectedFloor
                    ? 'bg-action-secondary/15 text-action-secondary'
                    : 'text-text-muted hover:text-text-secondary'
                }`}
              >
                {f.floorNumber}층
                {!f.floorPlanRef && (
                  <span className="text-[9px] text-status-fire" title="층 도면 미등록">
                    ●
                  </span>
                )}
              </button>
            ))}
        </div>

        {floor && (
          <div className="flex flex-col gap-3">
            {/* Floor plan mapping status */}
            <div className="flex items-center gap-2 text-[12px]">
              <span className="text-text-secondary">층 도면:</span>
              {floor.floorPlanRef ? (
                <span className="rounded bg-action-secondary/10 px-1.5 py-0.5 font-mono text-[11px] text-action-secondary">
                  {floor.floorPlanRef}
                </span>
              ) : (
                <span className="text-[11px] text-text-muted">미매핑 (MR-I에서 설정)</span>
              )}
            </div>

            {/* Home grid */}
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
              {floor.homes.map((home) => (
                <InstallHomeCard key={home.homeId} home={home} />
              ))}
            </div>
          </div>
        )}
      </section>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Home registration status card (install mode)
// ---------------------------------------------------------------------------
function InstallHomeCard({ home }: { home: Home }) {
  const allReady = home.homePlanRef !== null && home.rpi !== null && home.espNodes.length > 0

  return (
    <div
      className={`flex flex-col gap-2 rounded-lg border p-3 ${
        allReady
          ? 'border-status-clear/40 bg-surface-raised'
          : 'border-border-default bg-surface-raised'
      }`}
    >
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-semibold text-text-primary">{home.homeNumber}</span>
        {allReady && <span className="text-[10px] font-semibold text-status-clear">준비 완료</span>}
      </div>

      <div className="flex flex-col gap-0.5">
        <InstallStatusRow
          label="집 도면"
          ok={home.homePlanRef !== null}
          detail={home.homePlanRef ?? undefined}
        />
        <InstallStatusRow label="RPi" ok={home.rpi !== null} detail={home.rpi?.rpiDeviceId} />
        <InstallStatusRow
          label="ESP"
          ok={home.espNodes.length > 0}
          detail={home.espNodes.length > 0 ? `${home.espNodes.length}개` : undefined}
        />
      </div>
    </div>
  )
}

type StatusRowProps = {
  label: string
  ok: boolean
  detail?: string
}

function InstallStatusRow({ label, ok, detail }: StatusRowProps) {
  return (
    <div className="flex items-center gap-1.5 text-[11px]">
      <span className={ok ? 'text-status-clear' : 'text-border-strong'}>{ok ? '✓' : '○'}</span>
      <span className="w-12 flex-shrink-0 text-text-secondary">{label}</span>
      {detail ? (
        <span className="truncate font-mono text-[10px] text-text-muted">{detail}</span>
      ) : (
        <span className="text-text-muted">미등록</span>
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

  // RESCUE: non-target zones (liveState=null) are dimmed on the floor plan
  const dimmedZoneIds =
    mode === 'RESCUE'
      ? floor.homes
          .filter((h) => h.floorPlanZoneId && h.liveState === null)
          .map((h) => h.floorPlanZoneId!)
      : undefined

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
              dimmedZoneIds={dimmedZoneIds}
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
// Home plan detail panel (shown when a home is selected in monitoring mode)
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
