import { useRef, useState } from 'react'
import type { LiveState, LiveStatus } from '@/types/incident'
import { clientToImageCoords, lookupZoneAt, type ZoneIndexMap } from '../utils/zoneIndexLookup'
import type { FloorPlanPolygonJson } from '@/types/floorPlan'

const ZONE_HIGHLIGHT_FILL: Record<LiveStatus | 'SELECTED' | 'HOVER', string> = {
  STABLE: 'rgba(77,208,160,0.25)',
  WEAK: 'rgba(246,201,14,0.28)',
  NONE: 'rgba(42,63,90,0.3)',
  UNKNOWN: 'rgba(42,63,90,0.2)',
  SELECTED: 'rgba(77,208,255,0.35)',
  HOVER: 'rgba(255,255,255,0.18)',
}

export type ZoneStatus = {
  zoneId: string
  status: LiveStatus
}

type Props = {
  imageUrl: string
  displayOverlayUrl: string
  zoneIndexUrl: string
  zoneIndexMap: ZoneIndexMap
  zoneStatuses?: ZoneStatus[]
  dimmedZoneIds?: string[]
  selectedZoneId?: string | null
  onZoneClick?: (zoneId: string) => void
  liveState?: LiveState | null
  className?: string
  /** zone centroid 계산용 polygon (이미지 모드에서도 함께 제공됨) */
  polygonJson?: FloorPlanPolygonJson | null
  /** zone(집)별 재실 인원 — zone 중심에 인원 배지 표시 */
  zonePersonCounts?: Record<string, number>
}

/**
 * Sprint 7 — FLOOR 도면 이미지 모드 렌더러.
 *
 * - 배경: 원본 PNG (`imageUrl`)
 * - 그 위: 반투명 display overlay PNG (`displayOverlayUrl`)
 * - hover/click 판정: zone_index.png 픽셀 lookup (`zoneIndexUrl` + `zoneIndexMap`)
 * - status 채색은 zone 별 단순 광원 효과 (이미지 위 부드러운 highlight)
 */
export function FloorPlanImageView({
  imageUrl,
  displayOverlayUrl,
  zoneIndexUrl,
  zoneIndexMap,
  selectedZoneId,
  onZoneClick,
  liveState,
  className = '',
  polygonJson,
  zonePersonCounts,
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const imgRef = useRef<HTMLImageElement>(null)
  const [hoverZoneId, setHoverZoneId] = useState<string | null>(null)

  async function resolveZoneAt(clientX: number, clientY: number): Promise<string | null> {
    if (!containerRef.current || !imgRef.current) return null
    const rect = containerRef.current.getBoundingClientRect()
    const coords = clientToImageCoords(
      clientX,
      clientY,
      rect,
      imgRef.current.naturalWidth,
      imgRef.current.naturalHeight,
    )
    if (!coords) return null
    return lookupZoneAt(zoneIndexUrl, coords.x, coords.y, zoneIndexMap)
  }

  function handleMouseMove(e: React.MouseEvent) {
    void resolveZoneAt(e.clientX, e.clientY).then((zoneId) => {
      setHoverZoneId(zoneId)
    })
  }

  function handleClick(e: React.MouseEvent) {
    void resolveZoneAt(e.clientX, e.clientY).then((zoneId) => {
      if (zoneId && onZoneClick) onZoneClick(zoneId)
    })
  }

  const activeHighlightId = hoverZoneId ?? selectedZoneId ?? null
  const highlightColor = selectedZoneId
    ? ZONE_HIGHLIGHT_FILL.SELECTED
    : hoverZoneId
      ? ZONE_HIGHLIGHT_FILL.HOVER
      : null

  // zone(집)별 재실 인원 배지 — polygon centroid 를 0~1 정규화해 컨테이너 % 로 배치
  const personBadges =
    polygonJson && zonePersonCounts
      ? polygonJson.zones.flatMap((zone) => {
          const count = zonePersonCounts[zone.id] ?? 0
          if (count <= 0) return []
          const cx = zone.points.reduce((s, [x]) => s + x, 0) / zone.points.length
          const cy = zone.points.reduce((s, [, y]) => s + y, 0) / zone.points.length
          return [
            {
              id: zone.id,
              leftPct: (cx / polygonJson.width) * 100,
              topPct: (cy / polygonJson.height) * 100,
              count,
            },
          ]
        })
      : []

  return (
    <div
      ref={containerRef}
      className={`relative h-full w-full select-none ${className}`}
      style={{ backgroundColor: 'var(--color-surface-map)' }}
      onMouseMove={handleMouseMove}
      onMouseLeave={() => setHoverZoneId(null)}
      onClick={handleClick}
    >
      <img
        ref={imgRef}
        src={imageUrl}
        alt="FLOOR 도면"
        className="pointer-events-none absolute inset-0 h-full w-full object-contain"
        draggable={false}
      />
      <img
        src={displayOverlayUrl}
        alt=""
        className="pointer-events-none absolute inset-0 h-full w-full object-contain opacity-60"
        draggable={false}
      />
      {activeHighlightId && highlightColor && (
        <div
          className="pointer-events-none absolute inset-0 flex items-end justify-end p-2"
          style={{ mixBlendMode: 'normal' }}
        >
          <span
            className="rounded bg-black/60 px-2 py-0.5 text-base font-semibold text-white"
            style={{ backgroundColor: highlightColor }}
          >
            {activeHighlightId}
          </span>
        </div>
      )}
      {/* 사람 / 활성 ESP overlay — 좌표는 정규화 0~1 (Sprint 6 규약과 동일) */}
      {liveState && (
        <>
          {liveState.personPositions.map((pos, i) => (
            <span
              key={i}
              className="absolute -translate-x-1/2 -translate-y-1/2"
              style={{ left: `${Number(pos.x) * 100}%`, top: `${Number(pos.y) * 100}%` }}
              title="사람"
            >
              <span className="block h-3 w-3 rounded-full bg-status-fire ring-2 ring-black/30" />
            </span>
          ))}
          {liveState.aliveEspNodes.map((esp) => (
            <span
              key={esp.espNum}
              className="absolute -translate-x-1/2 -translate-y-1/2"
              style={{ left: `${Number(esp.x) * 100}%`, top: `${Number(esp.y) * 100}%` }}
              title={`wifi 단말 #${esp.espNum}`}
            >
              <span className="block h-2.5 w-2.5 rounded-full bg-action-secondary ring-2 ring-black/30" />
            </span>
          ))}
        </>
      )}

      {/* zone(집)별 재실 인원 배지 */}
      {personBadges.map((b) => (
        <span
          key={b.id}
          className="pulse-person pointer-events-none absolute flex -translate-x-1/2 -translate-y-1/2 items-center gap-0.5 rounded-full bg-status-fire px-1.5 py-0.5 text-sm font-bold text-white shadow-lg ring-2 ring-black/20"
          style={{ left: `${b.leftPct}%`, top: `${b.topPct}%` }}
          title={`재실 ${b.count}명`}
        >
          <span aria-hidden>👤</span>
          {b.count}
        </span>
      ))}
    </div>
  )
}
