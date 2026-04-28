import { useEffect, useLayoutEffect, useRef, type DependencyList } from 'react'
import { subscribe } from '@/lib/stompClient'
import type { WsEnvelope } from '@/types/ws'

type Handler = (envelope: WsEnvelope<string, unknown>) => void

/**
 * Subscribe to a STOMP topic for the lifetime of the component.
 * Unsubscribes automatically on unmount or when topic / deps change.
 *
 * @param topic  STOMP destination (e.g. '/topic/fire-buildings')
 * @param handler  callback invoked on each received envelope
 * @param deps  extra deps that trigger re-subscription (e.g. [buildingId])
 */
export function useStompSubscription(
  topic: string,
  handler: Handler,
  deps: DependencyList = [],
): void {
  // Keep ref current so the STOMP callback always calls the latest handler
  // without needing to re-subscribe every time handler identity changes
  const handlerRef = useRef(handler)
  useLayoutEffect(() => {
    handlerRef.current = handler
  })

  useEffect(() => {
    return subscribe(topic, (envelope) => handlerRef.current(envelope))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [topic, ...deps])
}
