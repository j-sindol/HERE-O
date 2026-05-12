import { useState, useMemo } from 'react'
import { Text, Line } from '@react-three/drei'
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
  const linePoints = useMemo(() => {
    const pts = zone.points.map(([x, y]) => [x, y, 0] as [number, number, number])
    return [...pts, pts[0]]
  }, [zone.points])
  return (
    <group rotation={[-Math.PI / 2, 0, 0]}>
      {/* Floor */}
      <mesh onClick={(e) => e.stopPropagation()}>
        <shapeGeometry args={[shape]} />
        <meshBasicMaterial color="#D0DCE8" transparent opacity={0.85} side={2} />
      </mesh>
      {/* Walls */}
      <mesh>
        <extrudeGeometry args={[shape, { depth: 2.4, bevelEnabled: false }]} />
        <meshBasicMaterial color="#C8D8E8" transparent opacity={0.12} side={2} />
      </mesh>
      {/* Border */}
      <Line points={linePoints} color="#A8C0D8" lineWidth={1} />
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
  onRemoveDraft: (draftId: string) => void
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
  onRemoveDraft,
  onUpdateExistingNode,
  className = '',
}: Props) {
  const [isDragging, setIsDragging] = useState(false)
  // 드래그 중 즉시 반영용 로컬 상태
  const [localNodes, setLocalNodes] = useState(() => existingNodes.map((n) => ({ ...n })))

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
            color="#FFFFFF"
            outlineColor="#000000"
            outlineWidth={0.04}
            anchorX="center"
            anchorY="middle"
          >
            {zone.label}
          </Text>
        )
      })}

      {/* Existing ESP nodes — draggable (orange) */}
      {localNodes.map((esp, idx) => (
        <DraggableEspMarker
          key={esp.espNum}
          x={Number(esp.x)}
          y={Number(esp.y)}
          espNum={esp.espNum}
          label={idx + 1}
          onDragStart={() => setIsDragging(true)}
          onUpdateEnd={(nx, nz) => {
            setIsDragging(false)
            setLocalNodes((prev) =>
              prev.map((n) => (n.espNum === esp.espNum ? { ...n, x: nx, y: nz } : n)),
            )
            onUpdateExistingNode(esp.espNum, nx, nz)
          }}
        />
      ))}

      {/* Draft nodes — blue, 클릭: 선택 / 선택된 상태서 재클릭: 삭제 */}
      {draftNodes.map((node, idx) => {
        const selected = node.draftId === selectedDraftId
        return (
          <group
            key={node.draftId}
            position={[node.x, 0.2, node.y]}
            onClick={(e) => {
              e.stopPropagation()
              if (selected) {
                onRemoveDraft(node.draftId)
              } else {
                onSelectDraft(node.draftId)
              }
            }}
          >
            <mesh>
              <sphereGeometry args={[0.14, 10, 10]} />
              <meshBasicMaterial color={selected ? '#63B3ED' : '#4E88F6'} />
            </mesh>
            {selected && (
              <mesh>
                <sphereGeometry args={[0.22, 10, 10]} />
                <meshBasicMaterial color="#63B3ED" transparent opacity={0.3} wireframe />
              </mesh>
            )}
            <Text
              position={[0, 0.28, 0]}
              fontSize={0.22}
              color={selected ? '#63B3ED' : '#4E88F6'}
              anchorX="center"
              anchorY="bottom"
            >
              {localNodes.length + idx + 1}
            </Text>
          </group>
        )
      })}
    </SceneRoot>
  )
}
