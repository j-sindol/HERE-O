import { useMemo } from 'react'
import { Text, Line } from '@react-three/drei'
import { SceneRoot } from '@/components/three/SceneRoot'
import { CameraRig } from './CameraRig'
import { PersonMarker3D } from './3d/PersonMarker3D'
import { EspNodeDot3D } from './3d/EspNodeDot3D'
import { TempBadge3D } from './3d/TempBadge3D'
import { polygonToShape, centroid } from '@/lib/three/polygonToShape'
import type { LiveState, LiveStatus } from '@/types/incident'

// ---------------------------------------------------------------------------
// Provisional schema — mirrors FloorPlanCanvas
// ---------------------------------------------------------------------------
type PolygonZone = { id: string; label: string; points: [number, number][] }
type FloorPlanPolygon = { width: number; height: number; zones: PolygonZone[] }

function isFloorPlanPolygon(v: unknown): v is FloorPlanPolygon {
  if (typeof v !== 'object' || v === null) return false
  const o = v as Record<string, unknown>
  return (
    typeof o.width === 'number' &&
    typeof o.height === 'number' &&
    Array.isArray(o.zones) &&
    (o.zones as unknown[]).every(
      (z) =>
        typeof z === 'object' &&
        z !== null &&
        typeof (z as Record<string, unknown>).id === 'string' &&
        Array.isArray((z as Record<string, unknown>).points),
    )
  )
}

// ---------------------------------------------------------------------------
// Zone colors by live status
// ---------------------------------------------------------------------------
const ZONE_COLOR: Record<LiveStatus, string> = {
  STABLE: '#1A4D3B',
  WEAK: '#4D3B0A',
  NONE: '#1A2840',
  UNKNOWN: '#1A2840',
}
const ZONE_COLOR_DEFAULT = '#1A2840'
const ZONE_OPACITY: Record<LiveStatus, number> = {
  STABLE: 0.65,
  WEAK: 0.65,
  NONE: 0.4,
  UNKNOWN: 0.35,
}

export type ZoneStatus3D = { zoneId: string; status: LiveStatus }

// ---------------------------------------------------------------------------
// Single zone mesh (floor slab + border line)
// ---------------------------------------------------------------------------
type ZoneMeshProps = {
  zone: PolygonZone
  status?: LiveStatus
  dimmed?: boolean
  selected?: boolean
  onClick?: () => void
}

function ZoneMesh({ zone, status, dimmed, selected, onClick }: ZoneMeshProps) {
  const shape = useMemo(() => polygonToShape(zone.points), [zone.points])
  const [cx, cy] = useMemo(() => centroid(zone.points), [zone.points])

  // Closed loop: append first point at end so Line renders a closed border
  const linePoints = useMemo(() => {
    const pts = zone.points.map(([x, y]) => [x, y, 0] as [number, number, number])
    return [...pts, pts[0]]
  }, [zone.points])

  const color = dimmed ? '#0F1623' : status ? ZONE_COLOR[status] : ZONE_COLOR_DEFAULT
  const opacity = dimmed ? 0.25 : status ? ZONE_OPACITY[status] : 0.45
  const borderColor = selected ? '#63B3ED' : dimmed ? '#1E2D42' : status ? '#2A7A5A' : '#2A3F5A'
  const borderWidth = selected ? 2 : 1

  return (
    <group>
      {/* Floor slab — extruded slightly (0.12m) to give depth */}
      <group rotation={[-Math.PI / 2, 0, 0]}>
        <mesh onClick={onClick} position={[0, 0, 0]}>
          <extrudeGeometry
            args={[shape, { depth: 0.12, bevelEnabled: false }]}
          />
          <meshStandardMaterial color={color} transparent opacity={opacity} />
        </mesh>
        {/* Thin walls (decorative, full room height) */}
        <mesh>
          <extrudeGeometry
            args={[shape, { depth: 2.4, bevelEnabled: false }]}
          />
          <meshStandardMaterial
            color={borderColor}
            transparent
            opacity={0.18}
            wireframe={false}
          />
        </mesh>
        {/* Border lines */}
        <Line points={linePoints} color={borderColor} lineWidth={borderWidth} />
      </group>

      {/* Zone label — world space, just above floor */}
      <Text
        position={[cx, 0.18, cy]}
        fontSize={0.55}
        color={dimmed ? '#2E3D52' : '#8BAAC8'}
        anchorX="center"
        anchorY="middle"
        renderOrder={1}
      >
        {zone.label}
      </Text>
      {dimmed && (
        <Text
          position={[cx, 0.18, cy + 0.8]}
          fontSize={0.45}
          color="#2E3D52"
          anchorX="center"
          anchorY="middle"
          renderOrder={1}
        >
          대상 외
        </Text>
      )}
    </group>
  )
}

// ---------------------------------------------------------------------------
// FloorPlan3D
// ---------------------------------------------------------------------------
type Props = {
  polygonJson: unknown
  zoneStatuses?: ZoneStatus3D[]
  dimmedZoneIds?: string[]
  selectedZoneId?: string | null
  onZoneClick?: (zoneId: string) => void
  liveState?: LiveState | null
  className?: string
}

export function FloorPlan3D({
  polygonJson,
  zoneStatuses,
  dimmedZoneIds,
  selectedZoneId,
  onZoneClick,
  liveState,
  className = '',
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
  const center: [number, number] = [width / 2, height / 2]

  return (
    <SceneRoot className={`h-full w-full ${className}`}>
      <CameraRig center={center} />
      {zones.map((zone) => (
        <ZoneMesh
          key={zone.id}
          zone={zone}
          status={statusMap.get(zone.id)}
          dimmed={dimmedSet.has(zone.id)}
          selected={zone.id === selectedZoneId}
          onClick={onZoneClick ? () => onZoneClick(zone.id) : undefined}
        />
      ))}
      {liveState && (
        <>
          {liveState.personPositions.map((pos, i) => (
            <PersonMarker3D
              key={i}
              x={pos.x}
              y={pos.y}
              label={pos.label}
              confidence={pos.confidence}
            />
          ))}
          {liveState.aliveEspNodes.map((esp) => (
            <EspNodeDot3D key={esp.espNum} x={esp.x} y={esp.y} espNum={esp.espNum} />
          ))}
          <TempBadge3D tmp={liveState.tmp} canvasWidth={width} canvasHeight={height} />
        </>
      )}
    </SceneRoot>
  )
}
