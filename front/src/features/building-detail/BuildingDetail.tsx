import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useBuildingDetailStore } from '@/stores/buildingDetailStore'
import { useIncidentsStore } from '@/stores/incidentsStore'
import { useBuildingDetail } from './hooks/useBuildingDetail'
import { useBuildingLiveTopic } from './hooks/useBuildingLiveTopic'
import { FloorPlanCanvas, type ZoneStatus } from './components/FloorPlanCanvas'
import { LiveHomeCard } from './components/LiveHomeCard'
import { closeIncident } from './api/closeIncident'
import { apiClient } from '@/lib/apiClient'
import { handleApiError } from '@/lib/handleApiError'
import { toast } from '@/lib/toast'
import {
  FloorPlanUploadCard,
  mapFloorPlan,
  mapHomePlan,
  clearHomePlan,
  useFloorPlanOcrSubscription,
} from '@/features/floor-plan'
import { registerRpi } from '@/features/building-install/api/registerRpi'
import { registerFireSensor } from '@/features/building-install/api/registerFireSensor'
import { deleteFireSensor } from '@/features/building-install/api/deleteFireSensor'
import { registerEspNodes } from '@/features/building-install/api/registerEspNodes'
import { updateEspNode } from '@/features/building-install/api/updateEspNode'
import { deleteEspNode } from '@/features/building-install/api/deleteEspNode'
import { triggerBaseline } from '@/features/building-install/api/triggerBaseline'
import { getBaseline } from '@/features/building-install/api/getBaseline'
import { getBaselineHistory } from '@/features/building-install/api/getBaselineHistory'
import { startRescue } from '@/features/building-install/api/startRescue'
import { powerOnEsp } from '@/features/building-install/api/powerOnEsp'
import { EspPlacementCanvas, type DraftEspNode } from './components/EspPlacementCanvas'
import { HomePlanImageView } from './components/HomePlanImageView'
import type { Baseline, BaselineHistoryItem } from '@/types/baseline'
import type {
  BuildingDetail as BuildingDetailType,
  Floor,
  FloorPlanRefMapEntry,
  Home,
} from '@/types/building'
import type { IncidentMode, LiveState, LiveStatus } from '@/types/incident'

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

// 화점지(FIRE) / 구조요청(RESCUE) 위치 라벨
const ORIGIN_LABEL: Record<IncidentMode, string> = {
  FIRE: '화점',
  RESCUE: '구조요청',
}

export function BuildingDetail({ buildingId }: Props) {
  const navigate = useNavigate()
  const { refresh } = useBuildingDetail(buildingId)

  const detail = useBuildingDetailStore((s) => s.detail)
  const reset = useBuildingDetailStore((s) => s.reset)
  const removeIncident = useIncidentsStore((s) => s.removeById)
  // 진입 의도(query param) + 활성 이벤트가 모두 있을 때만 감시 모드.
  // 건물 관리 페이지에서 들어오면 mode 파라미터가 없으므로 설치 모드.
  const [searchParams] = useSearchParams()
  const isMonitoring = searchParams.get('mode') === 'monitor' && detail?.activeIncident != null

  useBuildingLiveTopic(buildingId, isMonitoring)

  const [confirmClose, setConfirmClose] = useState(false)
  const [closing, setClosing] = useState(false)

  async function handleClose() {
    if (!detail?.activeIncident) return
    setClosing(true)
    try {
      const res = await closeIncident(detail.activeIncident.incidentId)
      removeIncident(res.incidentId)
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
        <span className="text-base text-text-muted">불러오는 중…</span>
      </div>
    )
  }

  const { activeIncident } = detail

  // 화점지/구조요청 위치 — ignitionHomeId 로 층/호실 역추적
  const ignitionInfo =
    isMonitoring && activeIncident?.ignitionHomeId
      ? (() => {
          for (const f of detail.floors) {
            const h = f.homes.find((x) => x.homeId === activeIncident.ignitionHomeId)
            if (h) return { floorNumber: f.floorNumber, homeNumber: h.homeNumber, mode: activeIncident.mode }
          }
          return null
        })()
      : null

  return (
    <div className="flex flex-1 flex-col p-6">
      {/* Header */}
      <div className="mb-6 flex items-start gap-3">
        <div className="flex flex-1 flex-col gap-0.5">
          <div className="flex items-center gap-2">
            <h2 className="text-2xl font-semibold text-text-primary">{detail.name}</h2>
            {ignitionInfo && (
              <span
                className={`rounded px-2 py-0.5 text-md font-bold ${MODE_CLASS[ignitionInfo.mode]}`}
              >
                {ORIGIN_LABEL[ignitionInfo.mode]} {ignitionInfo.floorNumber}층 {ignitionInfo.homeNumber}
              </span>
            )}
          </div>
          <span className="text-base text-text-secondary">{detail.address}</span>
        </div>
        <div className="flex flex-shrink-0 items-center gap-2">
          {isMonitoring && activeIncident ? (
            <span
              className={`rounded px-2.5 py-1 text-lg font-bold tracking-wide ${MODE_CLASS[activeIncident.mode]}`}
            >
              {MODE_LABEL[activeIncident.mode]} 감시 중
            </span>
          ) : (
            <span className="rounded border border-border-default px-2.5 py-1 text-lg font-medium text-text-secondary">
              설치 모드
            </span>
          )}
          {isMonitoring && !confirmClose && (
            <button
              type="button"
              onClick={() => setConfirmClose(true)}
              className="rounded border border-border-default px-2.5 py-1 text-lg font-medium text-text-secondary transition hover:border-status-fire/60 hover:text-status-fire"
            >
              상황 종료
            </button>
          )}
          {confirmClose && (
            <div className="flex items-center gap-1.5 rounded border border-status-fire/40 bg-surface-raised px-2.5 py-1">
              <span className="text-lg text-text-secondary">종료하시겠습니까?</span>
              <button
                type="button"
                onClick={handleClose}
                disabled={closing}
                className="rounded bg-status-fire px-2 py-0.5 text-md font-bold text-white disabled:opacity-50"
              >
                {closing ? '처리 중…' : '확인'}
              </button>
              <button
                type="button"
                onClick={() => setConfirmClose(false)}
                disabled={closing}
                className="rounded px-2 py-0.5 text-md text-text-muted hover:text-text-secondary disabled:opacity-50"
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
// Install view ([301] + [304] + [305])
// ---------------------------------------------------------------------------
type InstallViewProps = {
  detail: BuildingDetailType
  onRefresh: () => void
}

function InstallView({ detail, onRefresh }: InstallViewProps) {
  const [selectedFloor, setSelectedFloor] = useState<number>(detail.floors[0]?.floorNumber ?? 0)
  const [selectedZoneId, setSelectedZoneId] = useState<string | null>(null)
  const [selectedHomeId, setSelectedHomeId] = useState<string | null>(null)
  const [espEditHomeId, setEspEditHomeId] = useState<string | null>(null)

  // OCR 완료 push 수신 시 빌딩 상세 갱신 (도면 목록 최신화)
  useFloorPlanOcrSubscription(detail.buildingId, (payload) => {
    if (payload.data.ocrStatus === 'DONE' || payload.data.ocrStatus === 'FAILED') {
      onRefresh()
    }
  })

  const floor = detail.floors.find((f) => f.floorNumber === selectedFloor) ?? detail.floors[0]
  const floorPlanEntries = Object.values(detail.floorPlans)
  const homePlanEntries = Object.values(detail.homePlans)

  function handleFloorSelect(floorNumber: number) {
    setSelectedFloor(floorNumber)
    setSelectedZoneId(null)
    setSelectedHomeId(null)
    setEspEditHomeId(null)
  }

  return (
    <div className="flex flex-1 flex-col gap-8">
      {/* Section 1: Floor Plan Upload — 층/집 도면 좌우 분할 */}
      <section className="flex flex-col gap-3">
        <h3 className="text-lg font-semibold uppercase tracking-wide text-text-muted">도면 관리</h3>
        <div className="grid grid-cols-2 gap-4">
          {/* 왼쪽: 층 도면 */}
          <div className="flex flex-col gap-2">
            <span className="text-lg font-semibold text-text-secondary">층 도면</span>
            {floorPlanEntries.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {floorPlanEntries.map((plan) => (
                  <span
                    key={plan.floorPlanId}
                    className="rounded border border-border-subtle bg-surface-base px-2 py-0.5 font-mono text-md text-text-secondary"
                  >
                    FP-{detail.buildingId}-{plan.typeCode}
                  </span>
                ))}
              </div>
            )}
            <FloorPlanUploadCard
              buildingId={detail.buildingId}
              category="FLOOR"
              label="층 도면 업로드"
              onUploaded={onRefresh}
            />
          </div>
          {/* 오른쪽: 집 도면 */}
          <div className="flex flex-col gap-2">
            <span className="text-lg font-semibold text-text-secondary">집 도면</span>
            {homePlanEntries.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {homePlanEntries.map((plan) => (
                  <span
                    key={plan.floorPlanId}
                    className="rounded border border-border-subtle bg-surface-base px-2 py-0.5 font-mono text-md text-text-secondary"
                  >
                    HP-{detail.buildingId}-{plan.typeCode}
                  </span>
                ))}
              </div>
            )}
            <FloorPlanUploadCard
              buildingId={detail.buildingId}
              category="HOME"
              label="집 도면 업로드"
              onUploaded={onRefresh}
            />
          </div>
        </div>
      </section>

      {/* Section 2: Floor mapping [304 + 305] */}
      <section className="flex flex-col gap-3">
        <h3 className="text-lg font-semibold uppercase tracking-wide text-text-muted">층별 매핑</h3>

        {/* Floor tabs */}
        <div className="flex flex-wrap gap-1">
          {[...detail.floors]
            .sort((a, b) => b.floorNumber - a.floorNumber)
            .map((f) => (
              <button
                key={f.floorNumber}
                type="button"
                onClick={() => handleFloorSelect(f.floorNumber)}
                className={`flex items-center gap-1 rounded px-3 py-1 text-lg font-semibold transition ${
                  f.floorNumber === selectedFloor
                    ? 'bg-action-secondary/15 text-action-secondary'
                    : 'text-text-muted hover:text-text-secondary'
                }`}
              >
                {f.floorNumber}층
                {!f.floorPlanRef && (
                  <span className="text-sm text-status-fire" title="층 도면 미지정">
                    ●
                  </span>
                )}
              </button>
            ))}
        </div>

        {floor && (
          <FloorMappingPanel
            buildingId={detail.buildingId}
            floor={floor}
            floorPlans={floorPlanEntries}
            homePlans={homePlanEntries}
            selectedZoneId={selectedZoneId}
            onSelectZone={setSelectedZoneId}
            selectedHomeId={selectedHomeId}
            onSelectHome={setSelectedHomeId}
            espEditHomeId={espEditHomeId}
            onSetEspEditHome={setEspEditHomeId}
            hasActiveIncident={detail.activeIncident != null}
            onRefresh={() => {
              onRefresh()
              setSelectedZoneId(null)
              setSelectedHomeId(null)
              setEspEditHomeId(null)
            }}
            onDeviceSaved={onRefresh}
          />
        )}
      </section>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Floor mapping panel: [304]+[305]+[306/307]+[308/309]
// ---------------------------------------------------------------------------
type FloorMappingPanelProps = {
  buildingId: number
  floor: Floor
  floorPlans: FloorPlanRefMapEntry[]
  homePlans: FloorPlanRefMapEntry[]
  selectedZoneId: string | null
  onSelectZone: (zoneId: string | null) => void
  selectedHomeId: string | null
  onSelectHome: (homeId: string | null) => void
  espEditHomeId: string | null
  onSetEspEditHome: (homeId: string | null) => void
  onRefresh: () => void
  onDeviceSaved: () => void
  hasActiveIncident: boolean
}

function FloorMappingPanel({
  buildingId,
  floor,
  floorPlans,
  homePlans,
  selectedZoneId,
  onSelectZone,
  selectedHomeId,
  onSelectHome,
  espEditHomeId,
  onSetEspEditHome,
  onRefresh,
  onDeviceSaved,
  hasActiveIncident,
}: FloorMappingPanelProps) {
  const floorPlanEntry = floor.floorPlanRef
    ? floorPlans.find((p) => `FP-${buildingId}-${p.typeCode}` === floor.floorPlanRef)
    : null

  const zoneLabelOverrides = Object.fromEntries(
    floor.homes.filter((h) => h.floorPlanZoneId).map((h) => [h.floorPlanZoneId!, h.homeNumber]),
  )

  const zoneStatuses: ZoneStatus[] = floor.homes
    .filter((h) => h.floorPlanZoneId)
    .map((h) => ({ zoneId: h.floorPlanZoneId!, status: 'STABLE' as LiveStatus }))

  const selectedHome = floor.homes.find((h) => h.homeId === selectedHomeId) ?? null
  const espEditHome = floor.homes.find((h) => h.homeId === espEditHomeId) ?? null

  return (
    <div className="flex flex-col gap-4">
      {/* [304] Floor plan assignment */}
      <FloorPlanAssignRow
        key={`${floor.floorNumber}-${floor.floorPlanRef ?? ''}`}
        buildingId={buildingId}
        floor={floor}
        floorPlans={floorPlans}
        onSaved={onRefresh}
      />

      {/* [305] Zone mapping canvas */}
      {floor.floorPlanRef ? (
        <div className="flex gap-4">
          <div className="flex flex-1 flex-col gap-1">
            <div className="relative aspect-video w-full overflow-hidden rounded-lg border border-border-subtle">
              <FloorPlanCanvas
                polygonJson={floorPlanEntry?.polygonJson ?? null}
                imageUrl={floorPlanEntry?.s3ImageUrl ?? null}
                displayOverlayUrl={floorPlanEntry?.displayOverlayUrl ?? null}
                zoneIndexUrl={floorPlanEntry?.zoneIndexUrl ?? null}
                zoneIndexMap={floorPlanEntry?.zoneIndexMap ?? null}
                zoneStatuses={zoneStatuses}
                selectedZoneId={selectedZoneId}
                onZoneClick={(id) => onSelectZone(id === selectedZoneId ? null : id)}
                zoneLabelOverrides={zoneLabelOverrides}
              />
            </div>
            <p className="text-md text-text-muted">
              zone을 클릭하면 호실을 매핑할 수 있습니다. 녹색 = 매핑 완료.
            </p>
          </div>

          {selectedZoneId && (
            <ZoneMappingPanel
              key={selectedZoneId}
              buildingId={buildingId}
              floor={floor}
              zoneId={selectedZoneId}
              homePlans={homePlans}
              onSaved={onRefresh}
              onClose={() => onSelectZone(null)}
              hasActiveIncident={hasActiveIncident}
            />
          )}
        </div>
      ) : (
        <p className="rounded-lg border border-border-subtle bg-surface-base px-4 py-3 text-lg text-text-muted">
          층 도면을 먼저 지정하면 세대 위치를 매핑할 수 있습니다.
        </p>
      )}

      {/* [308] ESP placement panel — full width when active */}
      {espEditHome && (
        <EspPlacementPanel
          key={espEditHome.homeId}
          home={espEditHome}
          homePlans={homePlans}
          buildingId={buildingId}
          onDone={() => {
            onRefresh()
            onSetEspEditHome(null)
          }}
          onCancel={() => onSetEspEditHome(null)}
        />
      )}

      {/* Home device grid + install panel */}
      <div className="flex gap-4">
        <div className="flex-1">
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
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
                <InstallHomeCard home={home} />
              </button>
            ))}
          </div>
        </div>

        {selectedHome && (
          <HomeInstallPanel
            key={selectedHome.homeId}
            home={selectedHome}
            homePlans={homePlans}
            buildingId={buildingId}
            onSaved={onDeviceSaved}
            onClose={() => onSelectHome(null)}
            onStartEspEdit={() => {
              onSetEspEditHome(selectedHome.homeId)
              onSelectHome(null)
            }}
          />
        )}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// [304] Floor plan assignment row
// ---------------------------------------------------------------------------
type FloorPlanAssignRowProps = {
  buildingId: number
  floor: Floor
  floorPlans: FloorPlanRefMapEntry[]
  onSaved: () => void
}

function FloorPlanAssignRow({ buildingId, floor, floorPlans, onSaved }: FloorPlanAssignRowProps) {
  const currentPlanId = floor.floorPlanRef
    ? (floorPlans.find((p) => `FP-${buildingId}-${p.typeCode}` === floor.floorPlanRef)
        ?.floorPlanId ?? null)
    : null

  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(currentPlanId)
  const [saving, setSaving] = useState(false)

  async function handleSave() {
    if (!selectedPlanId) return
    setSaving(true)
    try {
      await mapFloorPlan(buildingId, floor.floorNumber, selectedPlanId)
      toast.success(`${floor.floorNumber}층 도면이 지정되었습니다.`)
      onSaved()
    } catch (err) {
      handleApiError(err)
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-lg text-text-secondary">층 도면:</span>
      {floor.floorPlanRef && (
        <span className="rounded bg-action-secondary/10 px-1.5 py-0.5 font-mono text-md text-action-secondary">
          {floor.floorPlanRef}
        </span>
      )}
      <select
        value={selectedPlanId ?? ''}
        onChange={(e) => setSelectedPlanId(e.target.value ? Number(e.target.value) : null)}
        disabled={saving}
        className="rounded border border-border-default bg-surface-base px-2 py-1 text-lg text-text-primary focus:border-action-primary focus:outline-none disabled:opacity-50"
      >
        <option value="">-- 선택 --</option>
        {floorPlans.map((plan) => (
          <option key={plan.floorPlanId} value={plan.floorPlanId}>
            FP-{buildingId}-{plan.typeCode}
          </option>
        ))}
      </select>
      <button
        type="button"
        onClick={handleSave}
        disabled={!selectedPlanId || saving || selectedPlanId === currentPlanId}
        className="rounded bg-action-primary px-3 py-1 text-lg font-semibold text-white transition hover:opacity-80 disabled:opacity-40"
      >
        {saving ? '저장 중…' : '저장'}
      </button>
    </div>
  )
}

// ---------------------------------------------------------------------------
// [305] Zone → home mapping panel
// ---------------------------------------------------------------------------
type ZoneMappingPanelProps = {
  buildingId: number
  floor: Floor
  zoneId: string
  homePlans: FloorPlanRefMapEntry[]
  onSaved: () => void
  onClose: () => void
  hasActiveIncident: boolean
}

function ZoneMappingPanel({
  buildingId,
  floor,
  zoneId,
  homePlans,
  onSaved,
  onClose,
  hasActiveIncident,
}: ZoneMappingPanelProps) {
  const currentHome = floor.homes.find((h) => h.floorPlanZoneId === zoneId) ?? null
  const selectableHomes = floor.homes.filter(
    (h) => !h.floorPlanZoneId || h.floorPlanZoneId === zoneId,
  )
  const currentHomePlanId = currentHome?.homePlanRef
    ? (homePlans.find((p) => `HP-${buildingId}-${p.typeCode}` === currentHome.homePlanRef)
        ?.floorPlanId ?? null)
    : null

  const [selectedHomeId, setSelectedHomeId] = useState<string>(currentHome?.homeId ?? '')
  const [selectedHomePlanId, setSelectedHomePlanId] = useState<number | null>(currentHomePlanId)
  const [saving, setSaving] = useState(false)
  const [clearing, setClearing] = useState(false)
  const [confirmClear, setConfirmClear] = useState(false)

  async function handleSave() {
    if (!selectedHomeId) return
    setSaving(true)
    try {
      await mapHomePlan(selectedHomeId, {
        zoneId,
        ...(selectedHomePlanId !== null ? { floorPlanId: selectedHomePlanId } : {}),
      })
      const label =
        floor.homes.find((h) => h.homeId === selectedHomeId)?.homeNumber ?? selectedHomeId
      toast.success(`${label} 세대가 매핑되었습니다.`)
      onSaved()
    } catch (err) {
      handleApiError(err)
      setSaving(false)
    }
  }

  async function handleClearPlan() {
    if (!currentHome) return
    setClearing(true)
    try {
      await clearHomePlan(currentHome.homeId)
      toast.success(`${currentHome.homeNumber} 도면 매핑이 해제되었습니다.`)
      onSaved()
      onClose()
    } catch (err) {
      handleApiError(err)
      setClearing(false)
      setConfirmClear(false)
    }
  }

  return (
    <div className="flex w-56 flex-shrink-0 flex-col gap-3 rounded-lg border border-border-default bg-surface-raised p-4">
      <div className="flex items-center justify-between">
        <span className="text-lg font-semibold text-text-primary">구역 매핑</span>
        <button
          type="button"
          onClick={onClose}
          className="text-xl leading-none text-text-muted hover:text-text-secondary"
        >
          ×
        </button>
      </div>

      <span className="rounded bg-surface-base px-1.5 py-0.5 font-mono text-md text-text-muted">
        {zoneId}
      </span>

      {currentHome && (
        <span className="text-md text-text-secondary">
          현재: <strong className="text-text-primary">{currentHome.homeNumber}</strong>
        </span>
      )}

      <label className="flex flex-col gap-1">
        <span className="text-md font-semibold text-text-secondary">호실 *</span>
        <select
          value={selectedHomeId}
          onChange={(e) => setSelectedHomeId(e.target.value)}
          disabled={saving}
          className="rounded border border-border-default bg-surface-base px-2 py-1 text-lg text-text-primary focus:border-action-primary focus:outline-none disabled:opacity-50"
        >
          <option value="">-- 선택 --</option>
          {selectableHomes.map((h) => (
            <option key={h.homeId} value={h.homeId}>
              {h.homeNumber}
            </option>
          ))}
        </select>
      </label>

      <label className="flex flex-col gap-1">
        <span className="text-md font-semibold text-text-secondary">집 도면 타입</span>
        <select
          value={selectedHomePlanId ?? ''}
          onChange={(e) => setSelectedHomePlanId(e.target.value ? Number(e.target.value) : null)}
          disabled={saving}
          className="rounded border border-border-default bg-surface-base px-2 py-1 text-lg text-text-primary focus:border-action-primary focus:outline-none disabled:opacity-50"
        >
          <option value="">-- 선택 안 함 --</option>
          {homePlans.map((plan) => (
            <option key={plan.floorPlanId} value={plan.floorPlanId}>
              HP-{buildingId}-{plan.typeCode}
            </option>
          ))}
        </select>
      </label>

      <button
        type="button"
        onClick={handleSave}
        disabled={!selectedHomeId || saving || clearing}
        className="rounded bg-action-primary px-3 py-1.5 text-lg font-semibold text-white transition hover:opacity-80 disabled:opacity-40"
      >
        {saving ? '저장 중…' : '저장'}
      </button>

      {currentHome && (
        <div className="border-t border-border-subtle pt-2">
          {confirmClear ? (
            <div className="flex flex-col gap-1.5">
              <p className="text-md text-status-fire">도면 매핑을 해제하시겠습니까?</p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => void handleClearPlan()}
                  disabled={clearing || hasActiveIncident}
                  className="flex-1 rounded bg-status-fire px-2 py-1 text-md font-semibold text-white transition hover:opacity-80 disabled:opacity-40"
                >
                  {clearing ? '해제 중…' : '확인'}
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmClear(false)}
                  disabled={clearing}
                  className="flex-1 rounded border border-border-default px-2 py-1 text-md text-text-secondary transition hover:border-action-primary disabled:opacity-40"
                >
                  취소
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setConfirmClear(true)}
              disabled={hasActiveIncident || saving}
              title={
                hasActiveIncident ? '진행 중인 이벤트가 있을 때는 해제할 수 없습니다.' : undefined
              }
              className="w-full rounded border border-status-fire/50 px-3 py-1 text-md text-status-fire transition hover:bg-status-fire/10 disabled:cursor-not-allowed disabled:opacity-40"
            >
              도면 매핑 해제
            </button>
          )}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Home registration status card (install mode)
// ---------------------------------------------------------------------------
function InstallHomeCard({ home }: { home: Home }) {
  const allReady =
    home.homePlanRef !== null &&
    home.rpi !== null &&
    home.fireSensor !== null &&
    home.espNodes.length > 0

  return (
    <div
      className={`flex flex-col gap-2 rounded-lg border p-3 ${
        allReady
          ? 'border-status-clear/40 bg-surface-raised'
          : 'border-border-default bg-surface-raised'
      }`}
    >
      <div className="flex items-center justify-between">
        <span className="text-lg font-semibold text-text-primary">{home.homeNumber}</span>
        {allReady && <span className="text-base font-semibold text-status-clear">준비 완료</span>}
      </div>

      <div className="flex flex-col gap-0.5">
        <InstallStatusRow
          label="집 도면"
          ok={home.homePlanRef !== null}
          detail={home.homePlanRef ?? undefined}
        />
        <InstallStatusRow label="중앙 단말" ok={home.rpi !== null} detail={home.rpi?.rpiDeviceId} />
        <InstallStatusRow
          label="화재 경보기"
          ok={home.fireSensor !== null}
          detail={home.fireSensor?.serialNumber}
        />
        <InstallStatusRow
          label="wifi 단말"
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
    <div className="flex items-center gap-1.5 text-md">
      <span className={ok ? 'text-status-clear' : 'text-border-strong'}>{ok ? '✓' : '○'}</span>
      <span className="w-20 flex-shrink-0 text-text-secondary">{label}</span>
      {detail ? (
        <span className="truncate font-mono text-base text-text-muted">{detail}</span>
      ) : (
        <span className="text-text-muted">미등록</span>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// [306] RPi + [307] 화재 경보기 + [308/309] ESP — home install panel
// ---------------------------------------------------------------------------
type HomeInstallPanelProps = {
  home: Home
  homePlans: FloorPlanRefMapEntry[]
  buildingId: number
  onSaved: () => void
  onClose: () => void
  onStartEspEdit: () => void
}

function HomeInstallPanel({
  home,
  homePlans,
  buildingId,
  onSaved,
  onClose,
  onStartEspEdit,
}: HomeInstallPanelProps) {
  return (
    <div className="flex w-64 flex-shrink-0 flex-col gap-4 rounded-lg border border-border-default bg-surface-raised p-4">
      <div className="flex items-center justify-between">
        <span className="text-lg font-semibold text-text-primary">{home.homeNumber}</span>
        <button
          type="button"
          onClick={onClose}
          className="text-xl leading-none text-text-muted hover:text-text-secondary"
        >
          ×
        </button>
      </div>

      <div className="flex flex-col gap-3 rounded-md border border-border-subtle bg-surface-base/40 p-3">
        <BaselineSection homeId={home.homeId} />
        <div className="border-t border-border-subtle pt-3">
          <RescueSection homeId={home.homeId} onTriggered={onSaved} />
        </div>
      </div>
      <RpiSection home={home} onSaved={onSaved} />
      <FireSensorSection home={home} onSaved={onSaved} />
      <HomePlanSection
        home={home}
        homePlans={homePlans}
        buildingId={buildingId}
        onSaved={onSaved}
      />
      <EspSection
        home={home}
        homePlans={homePlans}
        buildingId={buildingId}
        onSaved={onSaved}
        onStartEspEdit={onStartEspEdit}
      />
    </div>
  )
}

// [306] RPi 등록
function RpiSection({ home, onSaved }: { home: Home; onSaved: () => void }) {
  const [serial, setSerial] = useState(home.rpi?.rpiDeviceId ?? '')
  const [saving, setSaving] = useState(false)

  async function handleRegister() {
    const value = serial.trim()
    if (!value) return
    setSaving(true)
    try {
      const res = await registerRpi(home.homeId, value)
      if (!res.homeAssignmentPublished) {
        toast.error('중앙 단말 등록 완료. MQTT 발신 실패 — 네트워크를 확인해 주세요.')
      } else {
        toast.success('중앙 단말이 등록되었습니다.')
      }
      onSaved()
    } catch (err) {
      handleApiError(err)
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <span className="text-md font-semibold uppercase tracking-wide text-text-muted">
        중앙 단말
      </span>
      {home.rpi ? (
        <div className="rounded bg-surface-base px-2 py-1.5 font-mono text-md text-text-secondary">
          {home.rpi.rpiDeviceId}
        </div>
      ) : (
        <div className="flex flex-col gap-1.5">
          <input
            type="text"
            value={serial}
            onChange={(e) => setSerial(e.target.value)}
            placeholder="RPI-MAC-AA:BB:CC:DD:EE:FF"
            disabled={saving}
            className="rounded border border-border-default bg-surface-base px-2 py-1 text-lg font-mono text-text-primary placeholder:text-text-muted focus:border-action-primary focus:outline-none disabled:opacity-50"
          />
          <button
            type="button"
            onClick={handleRegister}
            disabled={!serial.trim() || saving}
            className="rounded bg-action-primary px-3 py-1 text-lg font-semibold text-white transition hover:opacity-80 disabled:opacity-40"
          >
            {saving ? '등록 중…' : '등록'}
          </button>
        </div>
      )}
    </div>
  )
}

// [307] 화재 경보기 등록 / 해제
function FireSensorSection({ home, onSaved }: { home: Home; onSaved: () => void }) {
  const [serial, setSerial] = useState('')
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)

  async function handleRegister() {
    const value = serial.trim()
    if (!value) return
    setSaving(true)
    try {
      const res = await registerFireSensor(home.homeId, value)
      if (!res.homeAssignmentPublished) {
        toast.error('화재 경보기 등록 완료. MQTT 발신 실패 — 네트워크를 확인해 주세요.')
      } else {
        toast.success('화재 경보기가 등록되었습니다.')
      }
      setSerial('')
      onSaved()
    } catch (err) {
      handleApiError(err)
      setSaving(false)
    }
  }

  async function handleDelete() {
    setDeleting(true)
    try {
      await deleteFireSensor(home.homeId)
      toast.success('화재 경보기 등록이 해제되었습니다.')
      onSaved()
    } catch (err) {
      handleApiError(err)
      setDeleting(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <span className="text-md font-semibold uppercase tracking-wide text-text-muted">
        화재 경보기
      </span>
      {home.fireSensor ? (
        <div className="flex items-center gap-2">
          <div className="min-w-0 flex-1 rounded bg-surface-base px-2 py-1.5 font-mono text-md text-text-secondary truncate">
            {home.fireSensor.serialNumber}
          </div>
          <button
            type="button"
            onClick={handleDelete}
            disabled={deleting}
            className="flex-shrink-0 rounded border border-status-fire/50 px-2 py-1 text-md text-status-fire transition hover:bg-status-fire/10 disabled:opacity-40"
          >
            {deleting ? '…' : '해제'}
          </button>
        </div>
      ) : (
        <div className="flex flex-col gap-1.5">
          <input
            type="text"
            value={serial}
            onChange={(e) => setSerial(e.target.value)}
            placeholder="FS-E83D-C182-29C4"
            disabled={saving}
            className="rounded border border-border-default bg-surface-base px-2 py-1 text-lg font-mono text-text-primary placeholder:text-text-muted focus:border-action-primary focus:outline-none disabled:opacity-50"
          />
          <button
            type="button"
            onClick={handleRegister}
            disabled={!serial.trim() || saving}
            className="rounded bg-action-primary px-3 py-1 text-lg font-semibold text-white transition hover:opacity-80 disabled:opacity-40"
          >
            {saving ? '등록 중…' : '등록'}
          </button>
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// [305b] 집 도면 타입 직접 지정
// ---------------------------------------------------------------------------
type HomePlanSectionProps = {
  home: Home
  homePlans: FloorPlanRefMapEntry[]
  buildingId: number
  onSaved: () => void
}

function HomePlanSection({ home, homePlans, buildingId, onSaved }: HomePlanSectionProps) {
  const currentPlanId = home.homePlanRef
    ? (homePlans.find((p) => `HP-${buildingId}-${p.typeCode}` === home.homePlanRef)?.floorPlanId ??
      null)
    : null

  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(currentPlanId)
  const [saving, setSaving] = useState(false)

  async function handleSave() {
    if (!selectedPlanId) return
    setSaving(true)
    try {
      await mapHomePlan(home.homeId, { floorPlanId: selectedPlanId })
      toast.success('집 도면이 지정되었습니다.')
      onSaved()
    } catch (err) {
      handleApiError(err)
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <span className="text-md font-semibold uppercase tracking-wide text-text-muted">집 도면</span>
      {home.homePlanRef ? (
        <div className="rounded bg-surface-base px-2 py-1.5 font-mono text-md text-text-secondary">
          {home.homePlanRef}
        </div>
      ) : (
        <div className="flex flex-col gap-1.5">
          {homePlans.length === 0 ? (
            <p className="text-md text-text-muted">등록된 집 도면이 없습니다.</p>
          ) : (
            <>
              <select
                value={selectedPlanId ?? ''}
                onChange={(e) => setSelectedPlanId(e.target.value ? Number(e.target.value) : null)}
                disabled={saving}
                className="rounded border border-border-default bg-surface-base px-2 py-1 text-lg text-text-primary focus:border-action-primary focus:outline-none disabled:opacity-50"
              >
                <option value="">-- 선택 --</option>
                {homePlans.map((plan) => (
                  <option key={plan.floorPlanId} value={plan.floorPlanId}>
                    HP-{buildingId}-{plan.typeCode}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={handleSave}
                disabled={!selectedPlanId || saving}
                className="rounded bg-action-primary px-3 py-1 text-lg font-semibold text-white transition hover:opacity-80 disabled:opacity-40"
              >
                {saving ? '저장 중…' : '저장'}
              </button>
            </>
          )}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// [309] ESP 단건 수정/삭제 + [308] ESP 일괄 등록 섹션
// ---------------------------------------------------------------------------
type EspSectionProps = {
  home: Home
  homePlans: FloorPlanRefMapEntry[]
  buildingId: number
  onSaved: () => void
  onStartEspEdit: () => void
}

function EspSection({ home, onSaved, onStartEspEdit }: EspSectionProps) {
  const hasHomePlan = home.homePlanRef !== null
  const hasNodes = home.espNodes.length > 0
  const [poweringOn, setPoweringOn] = useState(false)
  const [expanded, setExpanded] = useState(false)

  async function handlePowerOn() {
    setPoweringOn(true)
    try {
      const res = await powerOnEsp(home.homeId)
      if (!res.espPowerOnPublished) {
        toast.error('wifi 단말 켜기 명령 전송 실패 — MQTT 브로커를 확인해 주세요.')
      } else {
        toast.success('wifi 단말 전원 켜기 명령을 중앙 단말에 전송했습니다.')
      }
    } catch (err) {
      handleApiError(err)
    } finally {
      setPoweringOn(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <button
          type="button"
          onClick={() => hasNodes && setExpanded((v) => !v)}
          disabled={!hasNodes}
          className="flex items-center gap-1 text-md font-semibold uppercase tracking-wide text-text-muted transition hover:text-text-secondary disabled:cursor-default disabled:hover:text-text-muted"
        >
          {hasNodes && (
            <span className="text-base transition-transform" aria-hidden>
              {expanded ? '▼' : '▶'}
            </span>
          )}
          <span>wifi 단말 ({home.espNodes.length}개)</span>
        </button>
        <div className="flex items-center gap-1.5">
          {hasHomePlan && (
            <button
              type="button"
              onClick={onStartEspEdit}
              className="rounded border border-border-default px-2 py-0.5 text-md text-text-secondary transition hover:border-action-primary hover:text-action-primary"
            >
              배치 시작
            </button>
          )}
          {hasNodes && (
            <button
              type="button"
              onClick={handlePowerOn}
              disabled={poweringOn}
              className="rounded border border-action-secondary/60 px-2 py-0.5 text-md text-action-secondary transition hover:bg-action-secondary/10 disabled:opacity-40"
            >
              {poweringOn ? '전송 중…' : 'wifi 단말 켜기'}
            </button>
          )}
        </div>
      </div>

      {!hasHomePlan && (
        <p className="text-md text-text-muted">집 도면 매핑 후 wifi 단말을 등록할 수 있습니다.</p>
      )}

      {home.espNodes.length === 0 && hasHomePlan && (
        <p className="text-md text-text-muted">등록된 wifi 단말이 없습니다.</p>
      )}

      {expanded &&
        home.espNodes.map((esp, idx) => (
          <EspNodeRow
            key={esp.espNum}
            esp={esp}
            displayNum={idx + 1}
            homeId={home.homeId}
            onSaved={onSaved}
          />
        ))}
    </div>
  )
}

type EspNodeRowProps = {
  esp: { espNum: number; x: number; y: number }
  displayNum: number
  homeId: string
  onSaved: () => void
}

function EspNodeRow({ esp, displayNum, homeId, onSaved }: EspNodeRowProps) {
  const [deleting, setDeleting] = useState(false)

  async function handleDelete() {
    setDeleting(true)
    try {
      await deleteEspNode(homeId, esp.espNum)
      toast.success(`wifi 단말 #${displayNum} 삭제되었습니다.`)
      onSaved()
    } catch (err) {
      handleApiError(err)
      setDeleting(false)
    }
  }

  return (
    <div className="flex items-center justify-between gap-1 rounded border border-border-subtle bg-surface-base p-2 text-md">
      <div className="flex flex-col gap-0.5">
        <span className="font-mono text-text-secondary">wifi 단말 #{displayNum}</span>
        <span className="text-text-muted">
          x {esp.x} / y {esp.y}
        </span>
      </div>
      <button
        type="button"
        onClick={handleDelete}
        disabled={deleting}
        className="rounded px-1.5 py-0.5 text-text-muted hover:text-status-fire disabled:opacity-40"
      >
        {deleting ? '…' : '삭제'}
      </button>
    </div>
  )
}

// ---------------------------------------------------------------------------
// [308] ESP 일괄 등록 배치 패널
// ---------------------------------------------------------------------------
type EspPlacementPanelProps = {
  home: Home
  homePlans: FloorPlanRefMapEntry[]
  buildingId: number
  onDone: () => void
  onCancel: () => void
}

function EspPlacementPanel({
  home,
  homePlans,
  buildingId,
  onDone,
  onCancel,
}: EspPlacementPanelProps) {
  const homePlanEntry = home.homePlanRef
    ? homePlans.find((p) => `HP-${buildingId}-${p.typeCode}` === home.homePlanRef)
    : null
  const imageUrl = homePlanEntry?.s3ImageUrl ?? null

  const [draftNodes, setDraftNodes] = useState<DraftEspNode[]>([])
  const [selectedDraftId, setSelectedDraftId] = useState<string | null>(null)
  const [pendingUpdates, setPendingUpdates] = useState<Map<number, { x: number; y: number }>>(
    new Map(),
  )
  const [saving, setSaving] = useState(false)

  const maxExistingEspNum =
    home.espNodes.length > 0 ? Math.max(...home.espNodes.map((e) => e.espNum)) : 0
  const nextEspNum = maxExistingEspNum + draftNodes.length + 1

  function handleAddNode(x: number, y: number) {
    const draftId = `draft-${Date.now()}`
    setDraftNodes((prev) => [
      ...prev,
      {
        draftId,
        espNum: maxExistingEspNum + prev.length + 1,
        x,
        y,
      },
    ])
  }

  function removeDraft(draftId: string) {
    setDraftNodes((prev) => {
      const filtered = prev.filter((n) => n.draftId !== draftId)
      return filtered.map((n, i) => ({ ...n, espNum: maxExistingEspNum + i + 1 }))
    })
    if (selectedDraftId === draftId) setSelectedDraftId(null)
  }

  async function handleRegister() {
    if (draftNodes.length === 0 && pendingUpdates.size === 0) {
      toast.error('변경 사항이 없습니다.')
      return
    }
    setSaving(true)
    try {
      // 기존 ESP 위치 수정
      for (const [espNum, { x, y }] of pendingUpdates) {
        await updateEspNode(home.homeId, espNum, x, y)
      }
      if (pendingUpdates.size > 0) {
        toast.success(`wifi 단말 ${pendingUpdates.size}개 위치가 수정되었습니다.`)
      }
      // 새 ESP 일괄 등록
      if (draftNodes.length > 0) {
        const res = await registerEspNodes(
          home.homeId,
          draftNodes.map(({ espNum, x, y }) => ({ espNum, x, y })),
        )
        if (!res.layoutPublished) {
          toast.error(
            'wifi 단말 등록 완료. control/layout 발신 실패 — 중앙 단말 상태를 확인해 주세요.',
          )
        } else {
          toast.success(`wifi 단말 ${res.nodes.length}개가 등록되었습니다.`)
        }
      }
      onDone()
    } catch (err) {
      handleApiError(err)
      setSaving(false)
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-action-secondary/40 bg-surface-raised p-4">
      <div className="flex items-center justify-between">
        <span className="text-lg font-semibold text-text-primary">
          {home.homeNumber} — wifi 단말 배치
        </span>
        <button
          type="button"
          onClick={onCancel}
          className="text-xl leading-none text-text-muted hover:text-text-secondary"
        >
          ×
        </button>
      </div>

      <p className="text-md text-text-muted">
        도면 클릭 → wifi 단말 추가(파란). 주황 점 드래그 → 위치 수정.
      </p>

      <div className="relative aspect-video w-full overflow-hidden rounded-lg border border-border-subtle">
        <EspPlacementCanvas
          imageUrl={imageUrl}
          existingNodes={home.espNodes}
          draftNodes={draftNodes}
          selectedDraftId={selectedDraftId}
          onAddNode={handleAddNode}
          onSelectDraft={setSelectedDraftId}
          onRemoveDraft={removeDraft}
          onUpdateExistingNode={(espNum, x, y) => {
            setPendingUpdates((prev) => new Map(prev).set(espNum, { x, y }))
          }}
        />
      </div>

      {draftNodes.length > 0 && (
        <div className="flex flex-col gap-2">
          <span className="text-md font-semibold text-text-secondary">추가된 노드</span>
          {draftNodes.map((node) => (
            <div key={node.draftId} className="flex items-center gap-2">
              <span className="w-5 flex-shrink-0 text-md text-text-muted">{node.espNum}</span>
              <span className="flex-1 text-base text-text-muted font-mono">
                x {node.x} / y {node.y}
              </span>
              <button
                type="button"
                onClick={() => removeDraft(node.draftId)}
                disabled={saving}
                className="text-lg text-text-muted hover:text-status-fire disabled:opacity-40"
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="flex items-center gap-2">
        <span className="text-md text-text-muted">다음 espNum: {nextEspNum}</span>
        <div className="flex-1" />
        <button
          type="button"
          onClick={onCancel}
          disabled={saving}
          className="rounded border border-border-default px-3 py-1 text-lg text-text-secondary hover:bg-surface-base disabled:opacity-50"
        >
          취소
        </button>
        <button
          type="button"
          onClick={handleRegister}
          disabled={(draftNodes.length === 0 && pendingUpdates.size === 0) || saving}
          className="rounded bg-action-primary px-4 py-1 text-lg font-semibold text-white transition hover:opacity-80 disabled:opacity-40"
        >
          {saving
            ? '저장 중…'
            : draftNodes.length > 0 && pendingUpdates.size > 0
              ? `저장 (신규 ${draftNodes.length} + 수정 ${pendingUpdates.size})`
              : draftNodes.length > 0
                ? `등록 (${draftNodes.length}개)`
                : `위치 수정 저장 (${pendingUpdates.size}개)`}
        </button>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// [310][311][312] Baseline section
// ---------------------------------------------------------------------------
function BaselineSection({ homeId }: { homeId: string }) {
  const [baseline, setBaseline] = useState<Baseline | null>(null)
  const [baselineLoaded, setBaselineLoaded] = useState(false)
  const [triggering, setTriggering] = useState(false)
  const [showHistory, setShowHistory] = useState(false)
  const [history, setHistory] = useState<BaselineHistoryItem[]>([])
  const [loadingHistory, setLoadingHistory] = useState(false)

  useEffect(() => {
    void (async () => {
      try {
        const data = await getBaseline(homeId)
        setBaseline(data)
      } catch {
        setBaseline(null)
      } finally {
        setBaselineLoaded(true)
      }
    })()
  }, [homeId])

  async function handleTrigger() {
    setTriggering(true)
    try {
      await triggerBaseline(homeId, 'MANUAL_RECALIBRATION')
      toast.success('Baseline 재수집이 요청되었습니다.')
    } catch (err) {
      handleApiError(err)
    } finally {
      setTriggering(false)
    }
  }

  async function handleToggleHistory() {
    if (!showHistory && history.length === 0) {
      setLoadingHistory(true)
      try {
        const res = await getBaselineHistory(homeId)
        setHistory(res.items)
      } catch (err) {
        handleApiError(err)
      } finally {
        setLoadingHistory(false)
      }
    }
    setShowHistory((v) => !v)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="text-md font-semibold uppercase tracking-wide text-text-muted">
          Baseline
        </span>
        <button
          type="button"
          onClick={handleTrigger}
          disabled={!baselineLoaded || triggering}
          className="rounded border border-border-default px-2 py-0.5 text-md text-text-secondary transition hover:border-action-primary hover:text-action-primary disabled:opacity-40"
        >
          {triggering ? '요청 중…' : '재수집'}
        </button>
      </div>

      {!baselineLoaded && <p className="text-md text-text-muted">불러오는 중…</p>}

      {baselineLoaded && baseline === null && (
        <p className="text-md text-text-muted">Baseline 데이터가 없습니다.</p>
      )}

      {baseline !== null && (
        <div className="flex flex-col gap-1 rounded bg-surface-base px-2 py-1.5 text-md">
          <div className="flex justify-between">
            <span className="text-text-muted">버전</span>
            <span className="text-text-secondary">v{baseline.baselineVersion}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-text-muted">상태</span>
            <span
              className={
                baseline.status === 'ACTIVE'
                  ? 'text-status-safe'
                  : baseline.status === 'FAILED'
                    ? 'text-status-fire'
                    : 'text-status-warning'
              }
            >
              {baseline.status}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-text-muted">분산 설명력</span>
            <span className="text-text-secondary">
              {baseline.varianceExplained != null
                ? `${(baseline.varianceExplained * 100).toFixed(1)}%`
                : '-'}
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-text-muted">보정일</span>
            <span className="text-text-secondary">
              {baseline.calibratedAt
                ? new Date(baseline.calibratedAt).toLocaleDateString('ko-KR')
                : '-'}
            </span>
          </div>
        </div>
      )}

      <button
        type="button"
        onClick={() => void handleToggleHistory()}
        disabled={loadingHistory}
        className="text-left text-md text-action-primary hover:underline disabled:opacity-40"
      >
        {loadingHistory ? '불러오는 중…' : showHistory ? '이력 접기' : '이력 보기'}
      </button>

      {showHistory && !loadingHistory && history.length === 0 && (
        <p className="text-md text-text-muted">이력이 없습니다.</p>
      )}

      {showHistory && history.length > 0 && (
        <div className="flex flex-col gap-1">
          {history.map((item) => (
            <div
              key={`${item.baselineVersion}-${item.calibratedAt}`}
              className="flex flex-col gap-0.5 rounded border border-border-subtle bg-surface-base p-2 text-base"
            >
              <div className="flex justify-between">
                <span className="text-text-muted">v{item.baselineVersion}</span>
                <span
                  className={
                    item.status === 'ACTIVE'
                      ? 'text-status-safe'
                      : item.status === 'FAILED'
                        ? 'text-status-fire'
                        : 'text-status-warning'
                  }
                >
                  {item.status}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-text-muted">{item.triggerReason}</span>
                <span className="text-text-muted">
                  {item.varianceExplained != null
                    ? `${(item.varianceExplained * 100).toFixed(1)}%`
                    : '-'}
                </span>
              </div>
              <span className="text-text-muted">
                {item.calibratedAt ? new Date(item.calibratedAt).toLocaleDateString('ko-KR') : '-'}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// [315] RESCUE 시작 트리거
// ---------------------------------------------------------------------------
function RescueSection({ homeId, onTriggered }: { homeId: string; onTriggered: () => void }) {
  const [confirm, setConfirm] = useState(false)
  const [saving, setSaving] = useState(false)

  async function handleStart() {
    setSaving(true)
    try {
      await startRescue(homeId)
      toast.success('RESCUE 모드가 시작되었습니다.')
      onTriggered()
    } catch (err) {
      handleApiError(err)
      setSaving(false)
      setConfirm(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <span className="text-md font-semibold uppercase tracking-wide text-text-muted">
        긴급 구조
      </span>
      {!confirm ? (
        <button
          type="button"
          onClick={() => setConfirm(true)}
          className="rounded border border-status-critical/50 px-3 py-1.5 text-lg font-semibold text-status-critical transition hover:bg-status-critical/10"
        >
          RESCUE 시작
        </button>
      ) : (
        <div className="flex flex-col gap-1.5 rounded border border-status-critical/40 bg-surface-base p-2">
          <span className="text-md text-text-secondary">이 세대에 RESCUE 모드를 시작합니까?</span>
          <div className="flex gap-1.5">
            <button
              type="button"
              onClick={handleStart}
              disabled={saving}
              className="flex-1 rounded bg-status-critical px-2 py-1 text-md font-bold text-white disabled:opacity-50"
            >
              {saving ? '시작 중…' : '확인'}
            </button>
            <button
              type="button"
              onClick={() => setConfirm(false)}
              disabled={saving}
              className="flex-1 rounded border border-border-default px-2 py-1 text-md text-text-muted hover:text-text-secondary disabled:opacity-50"
            >
              취소
            </button>
          </div>
        </div>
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
          .map((f) => {
            const hasOccupant = f.homes.some(
              (h) => h.liveState && h.liveState.personCount > 0,
            )
            return (
              <button
                key={f.floorNumber}
                type="button"
                onClick={() => {
                  setSelectedFloor(f.floorNumber)
                  setSelectedHomeId(null)
                }}
                className={`flex items-center gap-1 rounded px-3 py-1 text-lg font-semibold transition ${
                  f.floorNumber === selectedFloor
                    ? 'bg-action-secondary/15 text-action-secondary'
                    : 'text-text-muted hover:text-text-secondary'
                }`}
              >
                {f.floorNumber}층
                {hasOccupant && (
                  <span
                    className="h-1.5 w-1.5 rounded-full bg-status-fire"
                    title="재실자 감지"
                  />
                )}
              </button>
            )
          })}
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

// 시연용 데모 토글 — 803호(멀티캠퍼스 역삼) 재실 토글. BE override 로 일원화 (BE 전송값만 변경).
const DEMO_OVERRIDE_HOME_ID = 'HOME-208-0803'

async function toggleDemoOccupancy(homeId: string) {
  try {
    await apiClient.post(`/demo/occupancy/${homeId}/toggle`)
  } catch {
    // 시연용 — 실패 무시
  }
}

function FloorView({ floor, detail, mode, selectedHomeId, onSelectHome }: FloorViewProps) {
  const [modalOpen, setModalOpen] = useState(false)
  const [modalHomeImageUrl, setModalHomeImageUrl] = useState<string | null>(null)
  const [modalHomeLabel, setModalHomeLabel] = useState('')
  const [modalLiveState, setModalLiveState] = useState<LiveState | null>(null)

  const floorPlan = floor.floorPlanRef ? detail.floorPlans[floor.floorPlanRef] : null

  const zoneStatuses: ZoneStatus[] = floor.homes
    .filter((h) => h.floorPlanZoneId && h.liveState)
    .map((h) => ({
      zoneId: h.floorPlanZoneId!,
      status: (h.liveState?.status ?? 'UNKNOWN') as LiveStatus,
    }))

  const dimmedZoneIds =
    mode === 'RESCUE'
      ? floor.homes
          .filter((h) => h.floorPlanZoneId && h.liveState === null)
          .map((h) => h.floorPlanZoneId!)
      : undefined

  // zone(집)별 재실 인원 — 층 도면 위 인원 배지용
  const zonePersonCounts: Record<string, number> = {}
  for (const h of floor.homes) {
    if (h.floorPlanZoneId && h.liveState && h.liveState.personCount > 0) {
      zonePersonCounts[h.floorPlanZoneId] = h.liveState.personCount
    }
  }

  const homeByZone = new Map(floor.homes.map((h) => [h.floorPlanZoneId, h]))
  const selectedHome = floor.homes.find((h) => h.homeId === selectedHomeId) ?? null
  const homePlan = selectedHome?.homePlanRef ? detail.homePlans[selectedHome.homePlanRef] : null

  function openModal(imageUrl: string | null, label: string, liveState: LiveState | null) {
    setModalHomeImageUrl(imageUrl)
    setModalHomeLabel(label)
    setModalLiveState(liveState)
    setModalOpen(true)
  }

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
              imageUrl={floorPlan.s3ImageUrl}
              displayOverlayUrl={floorPlan.displayOverlayUrl}
              zoneIndexUrl={floorPlan.zoneIndexUrl}
              zoneIndexMap={floorPlan.zoneIndexMap}
              zoneStatuses={zoneStatuses}
              dimmedZoneIds={dimmedZoneIds}
              selectedZoneId={selectedHome?.floorPlanZoneId ?? null}
              onZoneClick={handleZoneClick}
              zonePersonCounts={zonePersonCounts}
            />
          </div>
        ) : null}

        {/* Home card grid (always shown as fallback / supplemental) */}
        <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {floor.homes.map((home) => (
            <div key={home.homeId} className="relative">
              <button
                type="button"
                onClick={() => onSelectHome(home.homeId === selectedHomeId ? null : home.homeId)}
                className={`w-full rounded-lg border text-left transition ${
                  home.homeId === selectedHomeId
                    ? 'border-action-secondary/60 ring-1 ring-action-secondary/30'
                    : 'border-transparent hover:border-border-default'
                }`}
              >
                <LiveHomeCard home={home} mode={mode} />
              </button>
              {home.homeId === DEMO_OVERRIDE_HOME_ID && (
                <button
                  type="button"
                  aria-hidden
                  tabIndex={-1}
                  onClick={(e) => {
                    e.stopPropagation()
                    void toggleDemoOccupancy(home.homeId)
                  }}
                  className="absolute bottom-1 right-1 h-6 w-6 cursor-default opacity-0"
                />
              )}
            </div>
          ))}
        </div>
      </div>

      {/* HOME plan detail panel */}
      {selectedHome && (
        <HomePlanPanel
          home={selectedHome}
          imageUrl={homePlan?.s3ImageUrl ?? null}
          onOpenModal={() =>
            homePlan?.s3ImageUrl &&
            openModal(homePlan.s3ImageUrl, selectedHome.homeNumber, selectedHome.liveState)
          }
        />
      )}

      {/* HOME plan modal */}
      {modalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm"
          onClick={() => setModalOpen(false)}
        >
          <div
            className="relative flex w-[70vw] flex-col gap-3 rounded-xl border border-border-default bg-surface-raised p-5 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Modal header */}
            <div className="flex items-center justify-between">
              <span className="text-xl font-semibold text-text-primary">
                {modalHomeLabel} — 집 도면
              </span>
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className="text-2xl leading-none text-text-muted hover:text-text-secondary"
              >
                ×
              </button>
            </div>
            {/* Canvas */}
            <div className="aspect-video w-full overflow-hidden rounded-lg border border-border-subtle">
              <HomePlanImageView
                imageUrl={modalHomeImageUrl}
                liveState={modalLiveState}
                className="h-full w-full"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Home plan detail panel (shown when a home is selected in monitoring mode)
// ---------------------------------------------------------------------------
type HomePlanPanelProps = {
  home: Home
  imageUrl: string | null
  onOpenModal?: () => void
}

function HomePlanPanel({ home, imageUrl, onOpenModal }: HomePlanPanelProps) {
  return (
    <div className="flex w-72 flex-shrink-0 flex-col gap-3 rounded-lg border border-border-default bg-surface-raised p-4">
      <div className="flex items-center justify-between">
        <span className="text-lg font-semibold text-text-primary">{home.homeNumber}</span>
        {home.liveState && (
          <span className="text-lg text-text-secondary">인원 {home.liveState.personCount}명</span>
        )}
      </div>

      {/* HOME plan image — 클릭 시 모달 */}
      {imageUrl ? (
        <div
          className="relative aspect-square w-full cursor-pointer overflow-hidden rounded border border-border-subtle"
          onClick={onOpenModal}
          title="클릭하면 크게 볼 수 있습니다"
        >
          <HomePlanImageView
            imageUrl={imageUrl}
            liveState={home.liveState}
            className="h-full w-full"
          />
          <div className="absolute bottom-1 right-1 rounded bg-black/40 px-1.5 py-0.5 text-base text-white/70">
            클릭하여 확대
          </div>
        </div>
      ) : (
        <div className="flex aspect-square w-full items-center justify-center rounded border border-border-subtle text-lg text-text-muted">
          도면 미등록
        </div>
      )}

      {/* Live stats */}
      {home.liveState && (
        <div className="flex flex-col gap-1 text-lg text-text-secondary">
          <span>
            인원 <strong className="text-text-primary">{home.liveState.personCount}</strong>명
          </span>
          <span>wifi 단말 {home.liveState.aliveEspNodes.length}개 활성</span>
        </div>
      )}
    </div>
  )
}
