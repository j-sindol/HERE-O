import type { WsEnvelope } from '@/types/ws'

export function parseEnvelope<T extends string, D>(raw: string): WsEnvelope<T, D> | null {
  let parsed: unknown
  try {
    parsed = JSON.parse(raw)
  } catch {
    return null
  }
  if (
    typeof parsed !== 'object' ||
    parsed === null ||
    typeof (parsed as Record<string, unknown>)['type'] !== 'string' ||
    typeof (parsed as Record<string, unknown>)['timestamp'] !== 'string' ||
    !('data' in (parsed as object))
  ) {
    return null
  }
  return parsed as WsEnvelope<T, D>
}
