import axios from 'axios'
import { env } from '@/lib/env'
import { toApiError } from '@/lib/apiError'

export const apiClient = axios.create({
  baseURL: env.apiBaseUrl,
  timeout: 10_000,
  headers: {
    'Content-Type': 'application/json; charset=utf-8',
  },
})

apiClient.interceptors.response.use(
  (res) => res,
  (err) => Promise.reject(toApiError(err)),
)
