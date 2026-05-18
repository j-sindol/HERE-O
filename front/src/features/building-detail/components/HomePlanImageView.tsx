import type { LiveState } from '@/types/incident'

type Props = {
  imageUrl: string | null
  liveState?: LiveState | null
  className?: string
}

/**
 * HOME 도면을 이미지로 표시. 라이브 모니터링 시 활성 wifi 단말/사람 좌표는
 * 0~1 정규화된 좌표를 가정하고 컨테이너 % 위치로 변환한다.
 */
export function HomePlanImageView({ imageUrl, liveState, className = '' }: Props) {
  if (!imageUrl) {
    return (
      <div
        className={`flex items-center justify-center rounded bg-surface-panel text-[12px] text-text-muted ${className}`}
      >
        도면 이미지가 없습니다
      </div>
    )
  }

  return (
    <div className={`relative h-full w-full ${className}`}>
      <img
        src={imageUrl}
        alt="HOME 도면"
        className="pointer-events-none absolute inset-0 h-full w-full object-contain"
        draggable={false}
      />

      {liveState && (
        <>
          {liveState.aliveEspNodes.map((esp) => (
            <span
              key={esp.espNum}
              className="absolute -translate-x-1/2 -translate-y-1/2"
              style={{
                left: `${Number(esp.x) * 100}%`,
                top: `${Number(esp.y) * 100}%`,
              }}
              title={`wifi 단말 #${esp.espNum}`}
            >
              <span className="block h-2.5 w-2.5 rounded-full bg-action-secondary ring-2 ring-black/30" />
            </span>
          ))}
          {liveState.personPositions.map((pos, i) => (
            <span
              key={i}
              className="absolute -translate-x-1/2 -translate-y-1/2"
              style={{
                left: `${Number(pos.x) * 100}%`,
                top: `${Number(pos.y) * 100}%`,
              }}
              title="사람"
            >
              <span className="block h-3 w-3 rounded-full bg-status-fire ring-2 ring-black/30" />
            </span>
          ))}
        </>
      )}
    </div>
  )
}
