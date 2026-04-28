import { useBuildingDetailStore } from '@/stores/buildingDetailStore'
import { useBuildingDetail } from './hooks/useBuildingDetail'
import { useBuildingLiveTopic } from './hooks/useBuildingLiveTopic'
import { LiveHomeCard } from './components/LiveHomeCard'
import type { BuildingDetail as BuildingDetailType } from '@/types/building'
import type { IncidentMode } from '@/types/incident'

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

type MonitoringViewProps = {
  detail: BuildingDetailType
  mode: IncidentMode
}

function MonitoringView({ detail, mode }: MonitoringViewProps) {
  return (
    <div className="flex flex-col gap-6">
      {detail.floors.map((floor) => (
        <section key={floor.floorNumber}>
          <h3 className="mb-3 text-[13px] font-semibold text-text-secondary">
            {floor.floorNumber}층
          </h3>
          <div className="grid gap-2 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
            {floor.homes.map((home) => (
              <LiveHomeCard key={home.homeId} home={home} mode={mode} />
            ))}
          </div>
        </section>
      ))}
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
