import type { ReactNode } from 'react'
import type { LiveState, LiveStatus } from '@/types/incident'
import { PersonMarker } from './PersonMarker'
import { EspNodeDot } from './EspNodeDot'
import { isFloorPlanPolygon, type FloorPlanPolygonJson } from '@/types/floorPlan'
import { FloorPlanImageView } from './FloorPlanImageView'
import type { ZoneIndexMap } from '../utils/zoneIndexLookup'

function pointsAttr(points: [number, number][]): string {
  return points.map(([x, y]) => `${x},${y}`).join(' ')
}

// ---------------------------------------------------------------------------
// Status → visual style
// ---------------------------------------------------------------------------
const ZONE_FILL: Record<LiveStatus, string> = {
  STABLE: 'rgba(77,208,160,0.15)',
  WEAK: 'rgba(246,201,14,0.18)',
  NONE: 'rgba(42,63,90,0.25)',
  UNKNOWN: 'rgba(42,63,90,0.15)',
}

const ZONE_STROKE: Record<LiveStatus, string> = {
  STABLE: '#4DD0A0',
  WEAK: '#F6C90E',
  NONE: '#2A3F5A',
  UNKNOWN: '#2A3F5A',
}

const ZONE_PULSE: Record<LiveStatus, string> = {
  STABLE: '',
  WEAK: 'pulse-person',
  NONE: '',
  UNKNOWN: '',
}

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
export type ZoneStatus = {
  zoneId: string
  status: LiveStatus
}

type Props = {
  polygonJson: FloorPlanPolygonJson
  /** Per-zone status coloring (monitoring mode) */
  zoneStatuses?: ZoneStatus[]
  /** Zones to render as RESCUE non-target (dim + "대상 외" label) */
  dimmedZoneIds?: string[]
  /** Highlight the selected zone (install mode / Epic 4) */
  selectedZoneId?: string | null
  /** Zone click handler (hit-test) */
  onZoneClick?: (zoneId: string) => void
  /** Override zone label text — keyed by zoneId (install mapping mode) */
  zoneLabelOverrides?: Record<string, string>
  /** Live state overlays (monitoring HOME plan) */
  liveState?: LiveState | null
  className?: string
  /** Extra SVG content rendered on top */
  children?: ReactNode
  /** Sprint 7 — FLOOR pixel overlay 모드. imageUrl + displayOverlayUrl + zoneIndexUrl + map 모두 있으면 이미지 모드, 아니면 polygon fallback. */
  imageUrl?: string | null
  displayOverlayUrl?: string | null
  zoneIndexUrl?: string | null
  zoneIndexMap?: ZoneIndexMap | null
  /** zone(집)별 재실 인원 — zone 중심에 인원 배지 표시 (감시 모드) */
  zonePersonCounts?: Record<string, number>
}

export function FloorPlanCanvas({
  polygonJson,
  zoneStatuses,
  dimmedZoneIds,
  selectedZoneId,
  onZoneClick,
  zoneLabelOverrides,
  liveState,
  className = '',
  children,
  imageUrl,
  displayOverlayUrl,
  zoneIndexUrl,
  zoneIndexMap,
  zonePersonCounts,
}: Props) {
  // Sprint 7: FLOOR pixel overlay 모드 우선. AI 산출 4-셋 모두 갖춰지면 이미지 view, 아니면 polygon fallback.
  if (imageUrl && displayOverlayUrl && zoneIndexUrl && zoneIndexMap) {
    return (
      <FloorPlanImageView
        imageUrl={imageUrl}
        displayOverlayUrl={displayOverlayUrl}
        zoneIndexUrl={zoneIndexUrl}
        zoneIndexMap={zoneIndexMap}
        zoneStatuses={zoneStatuses}
        dimmedZoneIds={dimmedZoneIds}
        selectedZoneId={selectedZoneId}
        onZoneClick={onZoneClick}
        liveState={liveState}
        className={className}
        polygonJson={isFloorPlanPolygon(polygonJson) ? polygonJson : null}
        zonePersonCounts={zonePersonCounts}
      />
    )
  }

  if (!isFloorPlanPolygon(polygonJson)) {
    return (
      <div
        className={`flex items-center justify-center rounded bg-surface-panel text-base text-text-muted ${className}`}
      >
        도면 데이터 미지원
      </div>
    )
  }

  const { width, height, zones } = polygonJson
  const statusMap = new Map(zoneStatuses?.map((z) => [z.zoneId, z.status]))
  const dimmedSet = new Set(dimmedZoneIds ?? [])

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className={`h-full w-full ${className}`}
      style={{ background: 'var(--color-surface-map)' }}
    >
      {/* Zone polygons */}
      {zones.map((zone) => {
        const status = statusMap.get(zone.id)
        const selected = zone.id === selectedZoneId
        const dimmed = dimmedSet.has(zone.id)
        const interactive = !!onZoneClick

        // zone 너비·높이 기반 동적 fontSize (라벨 길이 고려)
        const xs = zone.points.map(([x]) => x)
        const ys = zone.points.map(([, y]) => y)
        const zw = Math.max(...xs) - Math.min(...xs)
        const zh = Math.max(...ys) - Math.min(...ys)
        const label = zoneLabelOverrides?.[zone.id] ?? zone.label
        const maxChars = Math.max(label.length, 1)
        const fontSize = Math.min((zw / maxChars) * 1.2, zh * 0.25, zw * 0.18)

        const fill = dimmed
          ? 'rgba(15,22,35,0.65)'
          : status
            ? ZONE_FILL[status]
            : 'rgba(30,45,66,0.4)'
        const stroke = dimmed ? '#1E2D42' : status ? ZONE_STROKE[status] : '#2A3F5A'
        const pulseClass = !dimmed && status ? ZONE_PULSE[status] : ''

        return (
          <g
            key={zone.id}
            onClick={() => onZoneClick?.(zone.id)}
            style={{ cursor: interactive ? 'pointer' : 'default' }}
          >
            <polygon
              points={pointsAttr(zone.points)}
              fill={fill}
              stroke={stroke}
              strokeWidth={selected ? 0.3 : 0.15}
              strokeDasharray={dimmed ? '0.4 0.3' : undefined}
              rx={0.2}
              className={pulseClass}
            />
            {selected && (
              <polygon
                points={pointsAttr(zone.points)}
                fill="none"
                stroke={stroke}
                strokeWidth={0.5}
                opacity={0.5}
              />
            )}
            {dimmed ? (
              <>
                <text
                  x={centroidX(zone.points)}
                  y={centroidY(zone.points) - fontSize * 0.7}
                  fontSize={fontSize}
                  fill="#3A4558"
                  textAnchor="middle"
                  dominantBaseline="middle"
                >
                  {label}
                </text>
                <text
                  x={centroidX(zone.points)}
                  y={centroidY(zone.points) + fontSize * 0.7}
                  fontSize={fontSize * 0.9}
                  fill="#2E3D52"
                  textAnchor="middle"
                  dominantBaseline="middle"
                >
                  대상 외
                </text>
              </>
            ) : (
              <text
                x={centroidX(zone.points)}
                y={centroidY(zone.points)}
                fontSize={fontSize}
                fontWeight={600}
                fill={status ? ZONE_STROKE[status] : '#3A4558'}
                textAnchor="middle"
                dominantBaseline="middle"
              >
                {label}
              </text>
            )}
            {!dimmed && (zonePersonCounts?.[zone.id] ?? 0) > 0 && (
              <g className="pulse-person">
                <circle
                  cx={centroidX(zone.points)}
                  cy={centroidY(zone.points) + fontSize * 1.5}
                  r={fontSize * 0.95}
                  fill="#FF4444"
                />
                <text
                  x={centroidX(zone.points)}
                  y={centroidY(zone.points) + fontSize * 1.5}
                  fontSize={fontSize}
                  fontWeight={700}
                  fill="#ffffff"
                  textAnchor="middle"
                  dominantBaseline="central"
                >
                  {zonePersonCounts![zone.id]}
                </text>
              </g>
            )}
          </g>
        )
      })}

      {/* Live overlays */}
      {liveState && (
        <>
          {liveState.aliveEspNodes.map((esp) => (
            <EspNodeDot key={esp.espNum} x={esp.x} y={esp.y} espNum={esp.espNum} />
          ))}
          {liveState.personPositions.map((pos, i) => (
            <PersonMarker
              key={i}
              x={pos.x}
              y={pos.y}
              label={pos.label}
              confidence={pos.confidence}
            />
          ))}
        </>
      )}

      {children}
    </svg>
  )
}

// ---------------------------------------------------------------------------
// Centroid helpers (simple average of polygon vertices)
// ---------------------------------------------------------------------------
function centroidX(points: [number, number][]): number {
  return points.reduce((s, [x]) => s + x, 0) / points.length
}

function centroidY(points: [number, number][]): number {
  return points.reduce((s, [, y]) => s + y, 0) / points.length
}
