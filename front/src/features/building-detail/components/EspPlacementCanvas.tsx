import { useRef, useState, useMemo, useEffect } from 'react'
import type { EspNode } from '@/types/device'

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

function centroidX(points: [number, number][]): number {
  return points.reduce((s, [x]) => s + x, 0) / points.length
}

function centroidY(points: [number, number][]): number {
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
  return { x: Math.round(p.x * 10) / 10, y: Math.round(p.y * 10) / 10 }
}

export type DraftEspNode = {
  draftId: string
  espNum: number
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
  onRemoveDraft: (draftId: string) => void
  onUpdateExistingNode: (espNum: number, x: number, y: number) => void
  className?: string
}

export function EspPlacementCanvas({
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
  const svgRef = useRef<SVGSVGElement>(null)
  // 드래그 중 위치 오버라이드만 state로 관리 (lazy initializer 재실행 문제 방지)
  const [posOverrides, setPosOverrides] = useState<Record<number, { x: number; y: number }>>({})
  const draggingRef = useRef<{ espNum: number } | null>(null)

  const safeNodes = useMemo(
    () => (existingNodes ?? []).filter((n) => n != null && n.espNum != null),
    [existingNodes],
  )
  const displayNodes = useMemo(
    () =>
      safeNodes.map((n) => {
        const ov = posOverrides[Number(n.espNum)]
        return ov ? { ...n, x: ov.x, y: ov.y } : { ...n }
      }),
    [safeNodes, posOverrides],
  )

  // 줌/팬용 viewBox 상태
  const [vb, setVb] = useState<{ x: number; y: number; w: number; h: number } | null>(null)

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
  const view = vb ?? { x: 0, y: 0, w: width, h: height }
  const viewBoxStr = `${view.x} ${view.y} ${view.w} ${view.h}`

  // 점 크기: 뷰포트 기준 일정 비율 유지
  const dotR = view.w * 0.018

  // passive: false 로 등록해야 preventDefault() 동작함
  useEffect(() => {
    const el = svgRef.current
    if (!el) return
    const handler = (e: WheelEvent) => {
      e.preventDefault()
      const coords = toSvgCoords(el, e.clientX, e.clientY)
      if (!coords) return
      const factor = e.deltaY > 0 ? 1.15 : 0.87
      setVb((prev) => {
        const cur = prev ?? { x: 0, y: 0, w: width, h: height }
        const newW = Math.max(width * 0.1, Math.min(width * 4, cur.w * factor))
        const newH = Math.max(height * 0.1, Math.min(height * 4, cur.h * factor))
        return {
          x: coords.x - (coords.x - cur.x) * (newW / cur.w),
          y: coords.y - (coords.y - cur.y) * (newH / cur.h),
          w: newW,
          h: newH,
        }
      })
    }
    el.addEventListener('wheel', handler, { passive: false })
    return () => el.removeEventListener('wheel', handler)
  }, [width, height])

  function handleBgClick(e: React.MouseEvent) {
    if (draggingRef.current) return
    if (!svgRef.current) return
    const coords = toSvgCoords(svgRef.current, e.clientX, e.clientY)
    if (!coords) return
    onAddNode(coords.x, coords.y)
    onSelectDraft(null)
  }

  function handleNodeMouseDown(e: React.MouseEvent, espNum: number) {
    e.stopPropagation()
    draggingRef.current = { espNum }
  }

  function handleMouseMove(e: React.MouseEvent) {
    if (!draggingRef.current || !svgRef.current) return
    const espNum = draggingRef.current.espNum // ref 변경 전에 먼저 캡처
    const coords = toSvgCoords(svgRef.current, e.clientX, e.clientY)
    if (!coords) return
    setPosOverrides((prev) => ({ ...prev, [espNum]: coords }))
  }

  function handleMouseUp(e: React.MouseEvent) {
    if (!draggingRef.current || !svgRef.current) return
    const espNum = draggingRef.current.espNum // ref 변경 전에 먼저 캡처
    draggingRef.current = null // 먼저 null 처리
    const coords = toSvgCoords(svgRef.current, e.clientX, e.clientY)
    if (coords) {
      onUpdateExistingNode(espNum, coords.x, coords.y)
      setPosOverrides((prev) => ({ ...prev, [espNum]: coords }))
    }
  }

  const labelSize = dotR * 1.4

  return (
    <svg
      ref={svgRef}
      viewBox={viewBoxStr}
      className={`h-full w-full cursor-crosshair ${className}`}
      style={{ background: 'var(--color-surface-map)', userSelect: 'none' }}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
    >
      {/* Background */}
      <rect
        x={view.x}
        y={view.y}
        width={view.w}
        height={view.h}
        fill="transparent"
        onClick={handleBgClick}
      />

      {/* Zones */}
      {zones.map((zone) => (
        <g key={zone.id}>
          <polygon
            points={pts(zone.points)}
            fill="rgba(208,220,232,0.5)"
            stroke="#7A9AB8"
            strokeWidth={view.w * 0.004}
            onClick={handleBgClick}
            style={{ cursor: 'crosshair' }}
          />
          <text
            x={centroidX(zone.points)}
            y={centroidY(zone.points)}
            fontSize={labelSize * 1.1}
            fill="#FFFFFF"
            stroke="#000000"
            strokeWidth={labelSize * 0.25}
            paintOrder="stroke"
            textAnchor="middle"
            dominantBaseline="middle"
            style={{ pointerEvents: 'none' }}
          >
            {zone.label}
          </text>
        </g>
      ))}

      {/* Existing ESP nodes — draggable (orange) */}
      {displayNodes.map((esp, idx) => (
        <g
          key={esp.espNum}
          transform={`translate(${Number(esp.x)},${Number(esp.y)})`}
          style={{ cursor: 'grab' }}
          onMouseDown={(e) => handleNodeMouseDown(e, esp.espNum)}
        >
          <circle r={dotR} fill="#F6AD55" />
          <text
            y={-dotR * 1.6}
            fontSize={labelSize}
            fill="#F6AD55"
            stroke="#000"
            strokeWidth={labelSize * 0.2}
            paintOrder="stroke"
            textAnchor="middle"
            dominantBaseline="middle"
            style={{ pointerEvents: 'none' }}
          >
            {idx + 1}
          </text>
        </g>
      ))}

      {/* Draft nodes — blue */}
      {draftNodes.map((node, idx) => {
        const selected = node.draftId === selectedDraftId
        return (
          <g
            key={node.draftId}
            transform={`translate(${node.x},${node.y})`}
            onClick={(e) => {
              e.stopPropagation()
              if (selected) {
                onRemoveDraft(node.draftId)
              } else {
                onSelectDraft(node.draftId)
              }
            }}
            style={{ cursor: 'pointer' }}
          >
            {selected && (
              <circle
                r={dotR * 2}
                fill="none"
                stroke="#63B3ED"
                strokeWidth={view.w * 0.003}
                opacity={0.7}
              />
            )}
            <circle r={dotR} fill={selected ? '#63B3ED' : '#4E88F6'} />
            <text
              y={-dotR * 1.6}
              fontSize={labelSize}
              fill={selected ? '#63B3ED' : '#4E88F6'}
              stroke="#000"
              strokeWidth={labelSize * 0.2}
              paintOrder="stroke"
              textAnchor="middle"
              dominantBaseline="middle"
              style={{ pointerEvents: 'none' }}
            >
              {safeNodes.length + idx + 1}
            </text>
          </g>
        )
      })}
    </svg>
  )
}
