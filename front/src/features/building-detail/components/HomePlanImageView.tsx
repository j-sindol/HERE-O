import { useRef, useState } from 'react'
import type { LiveState } from '@/types/incident'
import { imageNormToContainerPercent } from '../utils/imageNormalizedCoords'

type Props = {
  imageUrl: string | null
  liveState?: LiveState | null
  className?: string
}

/**
 * HOME 도면을 이미지로 표시. 라이브 모니터링 시 활성 wifi 단말/사람 좌표는
 * 0~1 정규화된 좌표를 가정하고 컨테이너 % 위치로 변환한다.
 *
 * `<img object-contain>` 의 letterbox 영역은 좌표 범위에서 제외 — 이미지 자연 비율을
 * 기준으로 표시 영역(offset+size)을 계산한 뒤 그 안의 % 로 점을 찍는다.
 */
export function HomePlanImageView({ imageUrl, liveState, className = '' }: Props) {
  const containerRef = useRef<HTMLDivElement>(null)
  const [naturalSize, setNaturalSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 })

  if (!imageUrl) {
    return (
      <div
        className={`flex items-center justify-center rounded bg-surface-panel text-[12px] text-text-muted ${className}`}
      >
        도면 이미지가 없습니다
      </div>
    )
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
    <div ref={containerRef} className={`relative h-full w-full ${className}`}>
      <img
        src={imageUrl}
        alt="HOME 도면"
        className="pointer-events-none absolute inset-0 h-full w-full object-contain"
        draggable={false}
        onLoad={(e) => {
          const t = e.currentTarget
          setNaturalSize({ w: t.naturalWidth, h: t.naturalHeight })
        }}
      />

      {liveState && (
        <>
          {liveState.aliveEspNodes.map((esp) => {
            const { leftPct, topPct } = renderPercent(Number(esp.x), Number(esp.y))
            return (
              <span
                key={esp.espNum}
                className="absolute -translate-x-1/2 -translate-y-1/2"
                style={{ left: `${leftPct}%`, top: `${topPct}%` }}
                title={`wifi 단말 #${esp.espNum}`}
              >
                <span className="block h-2.5 w-2.5 rounded-full bg-action-secondary ring-2 ring-black/30" />
              </span>
            )
          })}
          {liveState.personPositions.map((pos, i) => {
            const { leftPct, topPct } = renderPercent(Number(pos.x), Number(pos.y))
            return (
              <span
                key={i}
                className="absolute -translate-x-1/2 -translate-y-1/2"
                style={{ left: `${leftPct}%`, top: `${topPct}%` }}
                title="사람"
              >
                <span className="block h-3 w-3 rounded-full bg-status-fire ring-2 ring-black/30" />
              </span>
            )
          })}
        </>
      )}
    </div>
  )
}
