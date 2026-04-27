import axios from 'axios'
import type { ErrorResponse } from '@/types/api'

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details?: Record<string, unknown>

  constructor(status: number, code: string, message: string, details?: Record<string, unknown>) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

export function toApiError(err: unknown): ApiError {
  if (err instanceof ApiError) return err

  if (axios.isAxiosError<ErrorResponse>(err)) {
    const status = err.response?.status ?? 0
    const body = err.response?.data?.error
    const code = body?.code ?? (err.code ?? 'NETWORK_ERROR')
    const message = body?.message ?? err.message ?? '요청 처리 중 오류가 발생했습니다.'
    return new ApiError(status, code, message, body?.details)
  }

  if (err instanceof Error) {
    return new ApiError(0, 'UNKNOWN_ERROR', err.message)
  }

  return new ApiError(0, 'UNKNOWN_ERROR', '알 수 없는 오류가 발생했습니다.')
}
