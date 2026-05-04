import { useState, useMemo } from 'react'
import { Text } from '@react-three/drei'
import type { ThreeEvent } from '@react-three/fiber'
import { SceneRoot } from '@/components/three/SceneRoot'
import { CameraRig } from './CameraRig'
import { DraggableEspMarker } from './3d/DraggableEspMarker'
import { polygonToShape, centroid } from '@/lib/three/polygonToShape'
import type { EspNode } from '@/types/device'
import type { DraftEspNode } from './EspPlacementCanvas'

type PolygonZone = { id: string; label: string; points: [number, number][] }
type FloorPlanPolygon = { width: number; height: number; zones: PolygonZone[] }

function isFloorPlanPolygon(v: unknown): v is FloorPlanPolygon {
  if (typeof v !== 'object' || v === null) return false
  const o = v as Record<string, unknown>
  return typeof o.width === 'number' && typeof o.height === 'number' && Array.isArray(o.zones)
}

// Simple zone floor slab (no interaction — floor plane handles clicks)
function ZoneSlab({ zone }: { zone: PolygonZone }) {
  const shape = useMemo(() => polygonToShape(zone.points), [zone.points])
  return (
    <group rotation={[-Math.PI / 2, 0, 0]}>
      <mesh onClick={(e) => e.stopPropagation()}>
        <shapeGeometry args={[shape]} />
        <meshStandardMaterial color="#1A2840" transparent opacity={0.5} />
      </mesh>
    </group>
  )
}

type Props = {
  polygonJson: unknown
  existingNodes: EspNode[]
  draftNodes: DraftEspNode[]
  selectedDraftId: string | null
  onAddNode: (x: number, y: number) => void
  onSelectDraft: (draftId: string | null) => void
  onUpdateExistingNode: (espNum: number, x: number, y: number) => void
  className?: string
}

export function Esp3DPlacementCanvas({
  polygonJson,
  existingNodes,
  draftNodes,
  selectedDraftId,
  onAddNode,
  onSelectDraft,
  onUpdateExistingNode,
  className = '',
}: Props) {
  const [isDragging, setIsDragging] = useState(false)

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
  const center: [number, number] = [width / 2, height / 2]

  function handleFloorClick(e: ThreeEvent<MouseEvent>) {
    if (isDragging) return
    e.stopPropagation()
    const x = Math.round(e.point.x * 10) / 10
    const y = Math.round(e.point.z * 10) / 10
    onAddNode(x, y)
    onSelectDraft(null)
  }

  return (
    <SceneRoot className={`h-full w-full cursor-crosshair ${className}`}>
      <CameraRig center={center} enabled={!isDragging} />

      {/* Invisible floor plane — captures all clicks for node placement */}
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[width / 2, -0.01, height / 2]}
        onClick={handleFloorClick}
      >
        <planeGeometry args={[width * 2, height * 2]} />
        <meshBasicMaterial transparent opacity={0} />
      </mesh>

      {/* Zone floor slabs */}
      {zones.map((zone) => (
        <ZoneSlab key={zone.id} zone={zone} />
      ))}

      {/* Zone labels */}
      {zones.map((zone) => {
        const [cx, cy] = centroid(zone.points)
        return (
          <Text
            key={zone.id}
            position={[cx, 0.08, cy]}
            fontSize={0.5}
            color="#3A4558"
            anchorX="center"
            anchorY="middle"
          >
            {zone.label}
          </Text>
        )
      })}

      {/* Existing ESP nodes — draggable (orange) */}
      {existingNodes.map((esp) => (
        <DraggableEspMarker
          key={esp.espNum}
          x={esp.x}
          y={esp.y}
          espNum={esp.espNum}
          onDragStart={() => setIsDragging(true)}
          onUpdateEnd={(nx, nz) => {
            setIsDragging(false)
            onUpdateExistingNode(esp.espNum, nx, nz)
          }}
        />
      ))}

      {/* Draft nodes — blue, clickable to select */}
      {draftNodes.map((node) => {
        const selected = node.draftId === selectedDraftId
        return (
          <group
            key={node.draftId}
            position={[node.x, 0.35, node.y]}
            onClick={(e) => {
              e.stopPropagation()
              onSelectDraft(selected ? null : node.draftId)
            }}
          >
            <mesh>
              <sphereGeometry args={[0.28, 10, 10]} />
              <meshStandardMaterial
                color={selected ? '#63B3ED' : '#4E88F6'}
                emissive={selected ? '#1A4A8F' : '#0A2050'}
                emissiveIntensity={0.4}
              />
            </mesh>
            {selected && (
              <mesh>
                <sphereGeometry args={[0.42, 10, 10]} />
                <meshBasicMaterial color="#63B3ED" transparent opacity={0.25} wireframe />
              </mesh>
            )}
            <Text
              position={[0, 0.5, 0]}
              fontSize={0.26}
              color={selected ? '#63B3ED' : '#4E88F6'}
              anchorX="center"
              anchorY="bottom"
            >
              {node.espNum}
            </Text>
          </group>
        )
      })}
    </SceneRoot>
  )
}
