export type IsoDateTime = string

export type Pagination<T> = {
  items: T[]
  page: number
  size: number
  totalElements: number
  totalPages: number
}

export type ErrorBody = {
  code: string
  message: string
  details?: Record<string, unknown>
}

export type ErrorResponse = {
  error: ErrorBody
}
