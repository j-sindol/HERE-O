/**
 * Sprint 7 — FLOOR 도면 zone hit-test 픽셀 lookup
 *
 * `zone_index.png` (anti-aliasing 없는 단색 RGB fill 마스크) 를 off-screen canvas 에 로드해두고,
 * 컨테이너 좌표를 원본 이미지 좌표로 역변환한 뒤 픽셀 RGB 를 sample → `zoneIndexMap` 으로 zoneId 결정.
 *
 * `zoneIndexMap` 키 형식 두 가지 허용:
 *   - 정수 ID 문자열: "1", "2", ... → R=G=B=ID 또는 그 외 약속에 따라 처리
 *   - RGB 튜플 문자열: "r,g,b" — 명시적 매핑
 *
 * AI 측 산출 규약이 확정되면 본 유틸에서 그 규약에 맞게 키 lookup 만 조정.
 */

export type ZoneIndexMap = Record<string, string>

type Loaded = {
  ctx: CanvasRenderingContext2D
  width: number
  height: number
}

const cache = new Map<string, Promise<Loaded | null>>()

function loadZoneIndex(url: string): Promise<Loaded | null> {
  const cached = cache.get(url)
  if (cached) return cached

  const promise = new Promise<Loaded | null>((resolve) => {
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => {
      try {
        const canvas = document.createElement('canvas')
        canvas.width = img.naturalWidth
        canvas.height = img.naturalHeight
        const ctx = canvas.getContext('2d', { willReadFrequently: true })
        if (!ctx) {
          resolve(null)
          return
        }
        ctx.drawImage(img, 0, 0)
        resolve({ ctx, width: img.naturalWidth, height: img.naturalHeight })
      } catch {
        resolve(null)
      }
    }
    img.onerror = () => resolve(null)
    img.src = url
  })

  cache.set(url, promise)
  return promise
}

export type ImageRect = {
  /** 컨테이너 내 이미지 표시 영역 (object-contain 결과 좌상단 + 크기) — px */
  left: number
  top: number
  width: number
  height: number
}

/**
 * 컨테이너 좌표(`clientX/Y` 또는 컨테이너 relative)를 원본 이미지 좌표로 역변환.
 * `<img object-contain>` 가정 — 이미지가 컨테이너에 비율 보존으로 fit 된 영역.
 */
export function clientToImageCoords(
  clientX: number,
  clientY: number,
  containerRect: DOMRect,
  imageNaturalWidth: number,
  imageNaturalHeight: number,
): { x: number; y: number } | null {
  if (imageNaturalWidth <= 0 || imageNaturalHeight <= 0) return null

  // 컨테이너 내 object-contain 의 실제 표시 영역 계산
  const containerRatio = containerRect.width / containerRect.height
  const imageRatio = imageNaturalWidth / imageNaturalHeight

  let displayW: number
  let displayH: number
  let offsetX: number
  let offsetY: number

  if (imageRatio > containerRatio) {
    // 이미지가 더 wide → 좌우 꽉, 상하 letterbox
    displayW = containerRect.width
    displayH = containerRect.width / imageRatio
    offsetX = 0
    offsetY = (containerRect.height - displayH) / 2
  } else {
    // 이미지가 더 tall → 상하 꽉, 좌우 letterbox
    displayH = containerRect.height
    displayW = containerRect.height * imageRatio
    offsetX = (containerRect.width - displayW) / 2
    offsetY = 0
  }

  const relX = clientX - containerRect.left - offsetX
  const relY = clientY - containerRect.top - offsetY
  if (relX < 0 || relY < 0 || relX > displayW || relY > displayH) return null

  return {
    x: Math.round((relX / displayW) * imageNaturalWidth),
    y: Math.round((relY / displayH) * imageNaturalHeight),
  }
}

/**
 * `zone_index.png` 의 (x, y) 픽셀을 sample 해서 zoneId 를 반환.
 * 매핑 없는 픽셀 (배경/경계) 은 `null`.
 */
export async function lookupZoneAt(
  url: string,
  x: number,
  y: number,
  map: ZoneIndexMap,
): Promise<string | null> {
  const loaded = await loadZoneIndex(url)
  if (!loaded) return null
  if (x < 0 || y < 0 || x >= loaded.width || y >= loaded.height) return null

  const data = loaded.ctx.getImageData(x, y, 1, 1).data
  const r = data[0]
  const g = data[1]
  const b = data[2]
  const a = data[3]
  if (a === 0) return null

  // 우선: "r,g,b" 키
  const rgbKey = `${r},${g},${b}`
  if (map[rgbKey]) return map[rgbKey]

  // 다음: 정수 ID 키 (R 채널 그대로) — anti-aliasing 없는 그레이스케일 ID 마스크 케이스
  if (r === g && g === b) {
    const idKey = String(r)
    if (map[idKey]) return map[idKey]
  }

  return null
}
