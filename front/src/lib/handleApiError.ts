import { ApiError, toApiError } from '@/lib/apiError'
import { toast } from '@/lib/toast'

const MESSAGE_BY_CODE: Record<string, string> = {
  BUILDING_NOT_FOUND: '해당 건물을 찾을 수 없습니다.',
  HOME_NOT_FOUND: '해당 세대를 찾을 수 없습니다.',
  FLOOR_PLAN_NOT_FOUND: '도면을 찾을 수 없습니다.',
  HOME_PLAN_NOT_MAPPED: '집 도면을 먼저 매핑해 주세요.',
  ACTIVE_INCIDENT_EXISTS: '이미 진행 중인 이벤트가 있습니다.',
  INCIDENT_ALREADY_CLOSED: '이미 종료된 이벤트입니다.',
  DUPLICATE_FLOOR_NUMBER: '이미 등록된 층 번호입니다.',
  INVALID_FLOORS: '층 입력값이 올바르지 않습니다.',
  FLOOR_PLAN_BUILDING_MISMATCH: '해당 건물의 도면이 아닙니다.',
  BASELINE_NOT_FOUND: '활성 baseline이 없습니다.',
  NETWORK_ERROR: '네트워크 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.',
}

export function handleApiError(
  err: unknown,
  fallback = '요청 처리 중 오류가 발생했습니다.',
): ApiError {
  const apiError = toApiError(err)

  // apiClient 인터셉터에서 이미 토스트를 표시한 경우 중복 방지
  if (apiError.code === '__INTERCEPTED__') return apiError

  // 네트워크 단절 / 타임아웃 (인터셉터 미처리 경로)
  if (apiError.status === 0) {
    toast.error('네트워크 연결을 확인해 주세요. 잠시 후 다시 시도해 주세요.')
    return apiError
  }

  // 5xx 서버 오류 (인터셉터 미처리 경로)
  if (apiError.status >= 500) {
    toast.error('서버 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.')
    return apiError
  }

  const message = MESSAGE_BY_CODE[apiError.code] ?? apiError.message ?? fallback
  toast.error(message)
  return apiError
}
