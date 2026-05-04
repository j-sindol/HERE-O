function required(name: string, value: string | undefined): string {
  if (!value) throw new Error(`Missing required env var: ${name}`)
  return value
}

function requiredUrl(name: string, value: string | undefined): string {
  const v = required(name, value)
  try {
    new URL(v)
  } catch {
    throw new Error(`Env var ${name} must be a valid URL, got: "${v}"`)
  }
  return v
}

export const env = {
  apiBaseUrl: requiredUrl('VITE_API_BASE_URL', import.meta.env.VITE_API_BASE_URL),
  wsUrl: requiredUrl('VITE_WS_URL', import.meta.env.VITE_WS_URL),
  useMock: import.meta.env.VITE_USE_MOCK === 'true',
} as const
