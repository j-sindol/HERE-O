import axios from 'axios'
import { env } from '@/lib/env'
import { ApiError, toApiError } from '@/lib/apiError'
import { toast } from '@/lib/toast'

export const apiClient = axios.create({
  baseURL: env.apiBaseUrl,
  timeout: 10_000,
  headers: {
    'Content-Type': 'application/json; charset=utf-8',
  },
})

apiClient.interceptors.response.use(
  (res) => res,
  (err) => {
    const apiError = toApiError(err)

    // 네트워크 단절 / 타임아웃 — 응답 자체가 없는 경우
    if (apiError.status === 0) {
      toast.error('네트워크 연결을 확인해 주세요. 잠시 후 다시 시도해 주세요.')
      return Promise.reject(apiError)
    }

    // 5xx 서버 오류 — 비즈니스 에러 코드 없이 서버가 실패한 경우
    if (apiError.status >= 500) {
      toast.error('서버 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.')
      // 이후 handleApiError 호출부에서 중복 토스트 방지용 플래그
      return Promise.reject(new ApiError(apiError.status, '__INTERCEPTED__', apiError.message))
    }

    return Promise.reject(apiError)
  },
)
