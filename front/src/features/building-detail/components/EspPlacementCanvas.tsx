import { useRef, useState, useMemo } from 'react'
import type { EspNode } from '@/types/device'
import { clientToImageNorm, imageNormToContainerPercent } from '../utils/imageNormalizedCoords'

export type DraftEspNode = {
  draftId: string
  espNum: number
  /** 정규화 X 좌표 0~1 */
  x: number
  /** 정규화 Y 좌표 0~1 */
  y: number
}

type Props = {
  imageUrl: string | null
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
  imageUrl,
  existingNodes,
  draftNodes,
  selectedDraftId,
  onAddNode,
  onSelectDraft,
  onRemoveDraft,
  onUpdateExistingNode,
  className = '',
}: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const imgRef = useRef<HTMLImageElement>(null)
  const [posOverrides, setPosOverrides] = useState<Record<number, { x: number; y: number }>>({})
  const [naturalSize, setNaturalSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 })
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

  if (!imageUrl) {
    return (
      <div
        className={`flex items-center justify-center rounded bg-surface-panel text-[12px] text-text-muted ${className}`}
      >
        도면 이미지가 없습니다
      </div>
    )
  }

  function toImageNorm(clientX: number, clientY: number): { x: number; y: number } | null {
    if (!containerRef.current) return null
    return clientToImageNorm(
      clientX,
      clientY,
      containerRef.current.getBoundingClientRect(),
      naturalSize.w,
      naturalSize.h,
    )
  }

  function handleBgClick(e: React.MouseEvent) {
    if (draggingRef.current) return
    const coords = toImageNorm(e.clientX, e.clientY)
    if (!coords) return
    onAddNode(coords.x, coords.y)
    onSelectDraft(null)
  }

  function handleNodeMouseDown(e: React.MouseEvent, espNum: number) {
    e.stopPropagation()
    draggingRef.current = { espNum }
  }

  function handleMouseMove(e: React.MouseEvent) {
    if (!draggingRef.current) return
    const espNum = draggingRef.current.espNum
    const coords = toImageNorm(e.clientX, e.clientY)
    if (!coords) return
    setPosOverrides((prev) => ({ ...prev, [espNum]: coords }))
  }

  function handleMouseUp(e: React.MouseEvent) {
    if (!draggingRef.current) return
    const espNum = draggingRef.current.espNum
    draggingRef.current = null
    const coords = toImageNorm(e.clientX, e.clientY)
    if (!coords) return
    onUpdateExistingNode(espNum, coords.x, coords.y)
    setPosOverrides((prev) => ({ ...prev, [espNum]: coords }))
  }

  function renderPercent(normX: number, normY: number): { leftPct: number; topPct: number } {
    const rect = containerRef.current?.getBoundingClientRect()
    if (!rect) return { leftPct: normX * 100, topPct: normY * 100 }
    return imageNormToContainerPercent(
      normX,
      normY,
      rect.width,
      rect.height,
      naturalSize.w,
      naturalSize.h,
    )
  }

  return (
    <div
      ref={containerRef}
      className={`relative h-full w-full cursor-crosshair select-none ${className}`}
      style={{ backgroundColor: 'var(--color-surface-map)' }}
      onClick={handleBgClick}
      onMouseMove={handleMouseMove}
      onMouseUp={handleMouseUp}
      onMouseLeave={handleMouseUp}
    >
      <img
        ref={imgRef}
        src={imageUrl}
        alt="HOME 도면"
        className="pointer-events-none absolute inset-0 h-full w-full object-contain"
        draggable={false}
        onLoad={(e) => {
          const t = e.currentTarget
          setNaturalSize({ w: t.naturalWidth, h: t.naturalHeight })
        }}
      />

      {/* Existing ESP nodes (orange) */}
      {displayNodes.map((esp, idx) => {
        const { leftPct, topPct } = renderPercent(Number(esp.x), Number(esp.y))
        return (
          <button
            key={esp.espNum}
            type="button"
            onMouseDown={(e) => handleNodeMouseDown(e, esp.espNum)}
            onClick={(e) => e.stopPropagation()}
            className="absolute -translate-x-1/2 -translate-y-1/2 cursor-grab"
            style={{
              left: `${leftPct}%`,
              top: `${topPct}%`,
            }}
            aria-label={`wifi 단말 #${idx + 1}`}
          >
            <span className="block h-3 w-3 rounded-full bg-[#F6AD55] ring-2 ring-black/40" />
            <span
              className="absolute left-1/2 -top-4 -translate-x-1/2 whitespace-nowrap rounded bg-black/60 px-1 text-[10px] font-semibold text-[#F6AD55]"
              style={{ pointerEvents: 'none' }}
            >
              {idx + 1}
            </span>
          </button>
        )
      })}

      {/* Draft nodes (blue) */}
      {draftNodes.map((node, idx) => {
        const selected = node.draftId === selectedDraftId
        const { leftPct, topPct } = renderPercent(node.x, node.y)
        return (
          <button
            key={node.draftId}
            type="button"
            onClick={(e) => {
              e.stopPropagation()
              if (selected) {
                onRemoveDraft(node.draftId)
              } else {
                onSelectDraft(node.draftId)
              }
            }}
            className="absolute -translate-x-1/2 -translate-y-1/2 cursor-pointer"
            style={{
              left: `${leftPct}%`,
              top: `${topPct}%`,
            }}
            aria-label={`wifi 단말 draft #${safeNodes.length + idx + 1}`}
          >
            {selected && (
              <span className="absolute left-1/2 top-1/2 h-6 w-6 -translate-x-1/2 -translate-y-1/2 rounded-full border border-[#63B3ED] opacity-70" />
            )}
            <span
              className="block h-3 w-3 rounded-full ring-2 ring-black/40"
              style={{ backgroundColor: selected ? '#63B3ED' : '#4E88F6' }}
            />
            <span
              className="absolute left-1/2 -top-4 -translate-x-1/2 whitespace-nowrap rounded bg-black/60 px-1 text-[10px] font-semibold"
              style={{ color: selected ? '#63B3ED' : '#4E88F6', pointerEvents: 'none' }}
            >
              {safeNodes.length + idx + 1}
            </span>
          </button>
        )
      })}
    </div>
  )
}
