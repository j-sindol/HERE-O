import { useRef } from 'react'
import type { EspNode } from '@/types/device'

// Minimal polygon schema — same provisional structure as FloorPlanCanvas
type PolygonZone = { id: string; label: string; points: [number, number][] }
type FloorPlanPolygon = { width: number; height: number; zones: PolygonZone[] }

function isFloorPlanPolygon(v: unknown): v is FloorPlanPolygon {
  if (typeof v !== 'object' || v === null) return false
  const o = v as Record<string, unknown>
  return typeof o.width === 'number' && typeof o.height === 'number' && Array.isArray(o.zones)
}

function pts(points: [number, number][]): string {
  return points.map(([x, y]) => `${x},${y}`).join(' ')
}

function cx(points: [number, number][]): number {
  return points.reduce((s, [x]) => s + x, 0) / points.length
}

function cy(points: [number, number][]): number {
  return points.reduce((s, [, y]) => s + y, 0) / points.length
}

function toSvgCoords(
  svgEl: SVGSVGElement,
  clientX: number,
  clientY: number,
): { x: number; y: number } | null {
  const ctm = svgEl.getScreenCTM()
  if (!ctm) return null
  const pt = svgEl.createSVGPoint()
  pt.x = clientX
  pt.y = clientY
  const p = pt.matrixTransform(ctm.inverse())
  // Round to 1 decimal place
  return { x: Math.round(p.x * 10) / 10, y: Math.round(p.y * 10) / 10 }
}

export type DraftEspNode = {
  draftId: string
  espNum: number
  nodeId: string
  x: number
  y: number
}

type Props = {
  polygonJson: unknown
  existingNodes: EspNode[]
  draftNodes: DraftEspNode[]
  selectedDraftId: string | null
  onAddNode: (x: number, y: number) => void
  onSelectDraft: (draftId: string | null) => void
  className?: string
}

export function EspPlacementCanvas({
  polygonJson,
  existingNodes,
  draftNodes,
  selectedDraftId,
  onAddNode,
  onSelectDraft,
  className = '',
}: Props) {
  const svgRef = useRef<SVGSVGElement>(null)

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

  function handleBgClick(e: React.MouseEvent) {
    if (!svgRef.current) return
    const coords = toSvgCoords(svgRef.current, e.clientX, e.clientY)
    if (!coords) return
    onAddNode(coords.x, coords.y)
    onSelectDraft(null)
  }

  return (
    <svg
      ref={svgRef}
      viewBox={`0 0 ${width} ${height}`}
      className={`h-full w-full cursor-crosshair ${className}`}
      style={{ background: 'var(--color-surface-map)' }}
    >
      {/* Transparent background click target */}
      <rect x={0} y={0} width={width} height={height} fill="transparent" onClick={handleBgClick} />

      {/* Floor plan polygon zones */}
      {zones.map((zone) => (
        <g key={zone.id}>
          <polygon
            points={pts(zone.points)}
            fill="rgba(30,45,66,0.4)"
            stroke="#2A3F5A"
            strokeWidth={0.15}
            onClick={handleBgClick}
            style={{ cursor: 'crosshair' }}
          />
          <text
            x={cx(zone.points)}
            y={cy(zone.points)}
            fontSize={1.8}
            fill="#3A4558"
            textAnchor="middle"
            dominantBaseline="middle"
            style={{ pointerEvents: 'none' }}
          >
            {zone.label}
          </text>
        </g>
      ))}

      {/* Existing ESP nodes — grey, display only */}
      {existingNodes.map((esp) => (
        <g key={esp.nodeId} transform={`translate(${esp.x},${esp.y})`}>
          <circle r={2.5} fill="#4A5568" />
          <text
            y={-4.5}
            fontSize={2}
            fill="#718096"
            textAnchor="middle"
            dominantBaseline="middle"
            style={{ pointerEvents: 'none' }}
          >
            {esp.espNum}
          </text>
        </g>
      ))}

      {/* Draft nodes — blue, clickable to select */}
      {draftNodes.map((node) => {
        const selected = node.draftId === selectedDraftId
        return (
          <g
            key={node.draftId}
            transform={`translate(${node.x},${node.y})`}
            onClick={(e) => {
              e.stopPropagation()
              onSelectDraft(selected ? null : node.draftId)
            }}
            style={{ cursor: 'pointer' }}
          >
            {selected && (
              <circle r={5} fill="none" stroke="#63B3ED" strokeWidth={0.8} opacity={0.7} />
            )}
            <circle r={3} fill={selected ? '#63B3ED' : '#4E88F6'} />
            <text
              y={-5}
              fontSize={2}
              fontWeight={600}
              fill={selected ? '#63B3ED' : '#4E88F6'}
              textAnchor="middle"
              dominantBaseline="middle"
              style={{ pointerEvents: 'none' }}
            >
              {node.espNum}
            </text>
          </g>
        )
      })}
    </svg>
  )
}
