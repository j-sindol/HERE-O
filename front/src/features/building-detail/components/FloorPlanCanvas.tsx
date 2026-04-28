import type { ReactNode } from 'react'
import type { LiveState, LiveStatus } from '@/types/incident'
import { PersonMarker } from './PersonMarker'
import { EspNodeDot } from './EspNodeDot'
import { TempBadge } from './TempBadge'

// ---------------------------------------------------------------------------
// Provisional polygonJson schema — subject to change per GPU-team OCR output
// (api-spec [11] #3)
// ---------------------------------------------------------------------------
type PolygonZone = {
  id: string
  label: string
  points: [number, number][]
}

type FloorPlanPolygon = {
  width: number
  height: number
  zones: PolygonZone[]
}

function isFloorPlanPolygon(v: unknown): v is FloorPlanPolygon {
  if (typeof v !== 'object' || v === null) return false
  const o = v as Record<string, unknown>
  return (
    typeof o.width === 'number' &&
    typeof o.height === 'number' &&
    Array.isArray(o.zones) &&
    o.zones.every(
      (z: unknown) =>
        typeof z === 'object' &&
        z !== null &&
        typeof (z as Record<string, unknown>).id === 'string' &&
        Array.isArray((z as Record<string, unknown>).points),
    )
  )
}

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
  /** Raw polygonJson from API — validated at runtime */
  polygonJson: unknown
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
}: Props) {
  if (!isFloorPlanPolygon(polygonJson)) {
    return (
      <div
        className={`flex items-center justify-center rounded bg-surface-panel text-[12px] text-text-muted ${className}`}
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
                  y={centroidY(zone.points) - 1.2}
                  fontSize={1.5}
                  fill="#3A4558"
                  textAnchor="middle"
                  dominantBaseline="middle"
                >
                  {zoneLabelOverrides?.[zone.id] ?? zone.label}
                </text>
                <text
                  x={centroidX(zone.points)}
                  y={centroidY(zone.points) + 1.2}
                  fontSize={1.4}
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
                fontSize={1.8}
                fontWeight={600}
                fill={status ? ZONE_STROKE[status] : '#3A4558'}
                textAnchor="middle"
                dominantBaseline="middle"
              >
                {zoneLabelOverrides?.[zone.id] ?? zone.label}
              </text>
            )}
          </g>
        )
      })}

      {/* Live overlays */}
      {liveState && (
        <>
          {liveState.aliveEspNodes.map((esp) => (
            <EspNodeDot key={esp.nodeId} x={esp.x} y={esp.y} nodeId={esp.nodeId} />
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
          <TempBadge canvasWidth={width} tmp={liveState.tmp} />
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
