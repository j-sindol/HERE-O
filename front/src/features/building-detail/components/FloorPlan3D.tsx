import { useMemo } from 'react'
import { Text, Line } from '@react-three/drei'
import { SceneRoot } from '@/components/three/SceneRoot'
import { CameraRig } from './CameraRig'
import { PersonMarker3D } from './3d/PersonMarker3D'
import { EspNodeDot3D } from './3d/EspNodeDot3D'
import { polygonToShape, centroid } from '@/lib/three/polygonToShape'
import type { LiveState, LiveStatus } from '@/types/incident'
import {
  isFloorPlanPolygon,
  type FloorPlanPolygonJson,
  type FloorPlanPolygonShape,
} from '@/types/floorPlan'

type PolygonZone = FloorPlanPolygonShape['zones'][number]

// ---------------------------------------------------------------------------
// Zone colors by live status
// ---------------------------------------------------------------------------
const ZONE_COLOR: Record<LiveStatus, string> = {
  STABLE: '#4DD0A0',
  WEAK: '#F6C90E',
  NONE: '#8BACC8',
  UNKNOWN: '#8BACC8',
}
const ZONE_COLOR_DEFAULT = '#8BACC8'
const ZONE_OPACITY: Record<LiveStatus, number> = {
  STABLE: 0.75,
  WEAK: 0.75,
  NONE: 0.5,
  UNKNOWN: 0.4,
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

  const color = dimmed ? '#4A5A6A' : status ? ZONE_COLOR[status] : ZONE_COLOR_DEFAULT
  const opacity = dimmed ? 0.4 : status ? ZONE_OPACITY[status] : 0.6
  const borderColor = selected
    ? '#90CDF4'
    : dimmed
      ? '#4A5A6A'
      : status
        ? ZONE_COLOR[status]
        : '#A8C0D8'
  const borderWidth = selected ? 2 : 1

  return (
    <group>
      <group rotation={[-Math.PI / 2, 0, 0]}>
        {/* Floor slab */}
        <mesh onClick={onClick}>
          <shapeGeometry args={[shape]} />
          <meshBasicMaterial color={color} transparent opacity={opacity} side={2} />
        </mesh>
        {/* Walls — fixed light color so every zone looks the same */}
        <mesh>
          <extrudeGeometry args={[shape, { depth: 2.4, bevelEnabled: false }]} />
          <meshBasicMaterial color="#C8D8E8" transparent opacity={0.12} side={2} />
        </mesh>
        {/* Border lines */}
        <Line points={linePoints} color={borderColor} lineWidth={borderWidth} />
      </group>

      {/* Zone label */}
      <Text
        position={[cx, 0.18, cy]}
        fontSize={0.6}
        color={dimmed ? '#8A9AAA' : '#FFFFFF'}
        outlineColor="#000000"
        outlineWidth={0.04}
        anchorX="center"
        anchorY="middle"
        renderOrder={1}
      >
        {zone.label}
      </Text>
      {dimmed && (
        <Text
          position={[cx, 0.18, cy + 0.8]}
          fontSize={0.48}
          color="#8A9AAA"
          outlineColor="#000000"
          outlineWidth={0.03}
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
  polygonJson: FloorPlanPolygonJson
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
        </>
      )}
    </SceneRoot>
  )
}
