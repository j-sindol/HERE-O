import { Client, type StompSubscription } from '@stomp/stompjs'
import SockJS from 'sockjs-client'
import { env } from '@/lib/env'
import { parseEnvelope } from '@/lib/wsEnvelope'
import type { WsEnvelope } from '@/types/ws'

type AnyEnvelope = WsEnvelope<string, unknown>
type SubscriptionHandler = (envelope: AnyEnvelope) => void

// topic → registered handlers (persist across reconnects)
const topicHandlers = new Map<string, Set<SubscriptionHandler>>()
// topic → active STOMP subscription (invalidated on disconnect)
const activeStompSubs = new Map<string, StompSubscription>()

const stompClient = new Client({
  webSocketFactory: () => new SockJS(env.wsUrl) as unknown as WebSocket,
  reconnectDelay: 5000,
  onConnect: () => {
    // Randomise next reconnect delay for jitter
    stompClient.reconnectDelay = 5000 + Math.trunc(Math.random() * 1500)
    // Re-establish all registered topic subscriptions after connect / reconnect
    activeStompSubs.clear()
    for (const [topic, handlers] of topicHandlers.entries()) {
      if (handlers.size === 0) continue
      activeStompSubs.set(
        topic,
        stompClient.subscribe(topic, (frame) => {
          const envelope = parseEnvelope<string, unknown>(frame.body)
          if (envelope === null) return
          topicHandlers.get(topic)?.forEach((h) => h(envelope))
        }),
      )
    }
  },
  onStompError: (frame) => {
    console.error('[STOMP] broker error:', frame.headers['message'])
  },
})

stompClient.activate()

/**
 * Subscribe to a STOMP topic.
 * Returns an unsubscribe function — call it on component unmount.
 * If the client is not yet connected the subscription will be activated
 * automatically once the connection is established (or re-established).
 */
export function subscribe(topic: string, handler: SubscriptionHandler): () => void {
  if (!topicHandlers.has(topic)) {
    topicHandlers.set(topic, new Set())
  }
  const handlers = topicHandlers.get(topic)!
  handlers.add(handler)

  // If already connected and no underlying STOMP sub for this topic yet, create one now
  if (stompClient.connected && !activeStompSubs.has(topic)) {
    activeStompSubs.set(
      topic,
      stompClient.subscribe(topic, (frame) => {
        const envelope = parseEnvelope<string, unknown>(frame.body)
        if (envelope === null) return
        topicHandlers.get(topic)?.forEach((h) => h(envelope))
      }),
    )
  }

  return () => {
    handlers.delete(handler)
    if (handlers.size === 0) {
      activeStompSubs.get(topic)?.unsubscribe()
      activeStompSubs.delete(topic)
      topicHandlers.delete(topic)
    }
  }
}
