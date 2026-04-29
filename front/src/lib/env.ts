function required(name: string, value: string | undefined): string {
  if (!value) {
    throw new Error(`Missing required env var: ${name}`)
  }
  return value
}

export const env = {
  apiBaseUrl: required('VITE_API_BASE_URL', import.meta.env.VITE_API_BASE_URL),
  wsUrl: required('VITE_WS_URL', import.meta.env.VITE_WS_URL),
  useMock: import.meta.env.VITE_USE_MOCK === 'true',
} as const
