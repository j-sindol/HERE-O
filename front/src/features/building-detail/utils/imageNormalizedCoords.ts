/**
 * `<img class="object-contain">` 컨테이너에서 letterbox 영역을 제외한
 * **이미지가 실제로 표시되는 사각형** 을 기준으로 좌표를 정규화/역변환하는 유틸.
 *
 * 컨테이너 전체 % 로 좌표를 다루면 컨테이너와 이미지의 비율이 다를 때 letterbox 의
 * 빈 공간까지 좌표 범위에 포함되어 도면 위치가 어긋난다. 본 유틸은 입력(클릭/드래그)
 * 과 출력(점 렌더)에 동일한 image display rect 를 적용한다.
 */

export type ImageDisplayRect = {
  /** 컨테이너 좌상단 기준 letterbox offset — px */
  offsetX: number
  offsetY: number
  /** 컨테이너 안에서 이미지가 차지하는 실제 영역 크기 — px */
  displayW: number
  displayH: number
}

export function getImageDisplayRect(
  containerW: number,
  containerH: number,
  naturalW: number,
  naturalH: number,
): ImageDisplayRect | null {
  if (containerW <= 0 || containerH <= 0 || naturalW <= 0 || naturalH <= 0) return null

  const containerRatio = containerW / containerH
  const imageRatio = naturalW / naturalH

  if (imageRatio > containerRatio) {
    const displayW = containerW
    const displayH = containerW / imageRatio
    return {
      offsetX: 0,
      offsetY: (containerH - displayH) / 2,
      displayW,
      displayH,
    }
  } else {
    const displayH = containerH
    const displayW = containerH * imageRatio
    return {
      offsetX: (containerW - displayW) / 2,
      offsetY: 0,
      displayW,
      displayH,
    }
  }
}

function clamp01(v: number): number {
  return Math.min(1, Math.max(0, v))
}

/**
 * 클라이언트 좌표(`clientX/Y`) 를 image display rect 기준 0~1 정규화 좌표로 변환.
 * 표시 영역 밖이면 `null`.
 */
export function clientToImageNorm(
  clientX: number,
  clientY: number,
  containerRect: DOMRect,
  naturalW: number,
  naturalH: number,
): { x: number; y: number } | null {
  const rect = getImageDisplayRect(containerRect.width, containerRect.height, naturalW, naturalH)
  if (!rect) return null

  const relX = clientX - containerRect.left - rect.offsetX
  const relY = clientY - containerRect.top - rect.offsetY
  if (relX < 0 || relY < 0 || relX > rect.displayW || relY > rect.displayH) return null

  return {
    x: clamp01(Math.round((relX / rect.displayW) * 1000) / 1000),
    y: clamp01(Math.round((relY / rect.displayH) * 1000) / 1000),
  }
}

/**
 * 정규화 좌표(0~1) 를 컨테이너 기준 % 위치로 변환 (CSS `left/top` 용).
 * letterbox offset 포함. 이미지 자연 비율을 모르면 (`naturalW/H <= 0`) 컨테이너
 * 전체 기준 % 로 fallback — 첫 렌더 시 자연 비율이 아직 안 들어왔을 때 깜빡임 방지.
 */
export function imageNormToContainerPercent(
  normX: number,
  normY: number,
  containerW: number,
  containerH: number,
  naturalW: number,
  naturalH: number,
): { leftPct: number; topPct: number } {
  const rect = getImageDisplayRect(containerW, containerH, naturalW, naturalH)
  if (!rect) {
    return { leftPct: normX * 100, topPct: normY * 100 }
  }
  const pxX = rect.offsetX + normX * rect.displayW
  const pxY = rect.offsetY + normY * rect.displayH
  return {
    leftPct: (pxX / containerW) * 100,
    topPct: (pxY / containerH) * 100,
  }
}
