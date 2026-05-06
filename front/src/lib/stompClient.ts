import { Client, type StompSubscription } from '@stomp/stompjs'
import SockJS from 'sockjs-client'
import { env } from '@/lib/env'
import { parseEnvelope } from '@/lib/wsEnvelope'
import { mockSubscribe } from '@/mocks/mockTransport'
import type { WsEnvelope } from '@/types/ws'
import { useUiStore } from '@/stores/uiStore'

type AnyEnvelope = WsEnvelope<string, unknown>
type SubscriptionHandler = (envelope: AnyEnvelope) => void

// topic → registered handlers (persist across reconnects)
const topicHandlers = new Map<string, Set<SubscriptionHandler>>()
// topic → active STOMP subscription (invalidated on disconnect)
const activeStompSubs = new Map<string, StompSubscription>()

// SockJS requires http(s):// — convert wss/ws scheme automatically
const sockjsUrl = env.wsUrl.replace(/^wss:\/\//, 'https://').replace(/^ws:\/\//, 'http://')

// Only activate real STOMP client when not in mock mode
const stompClient = new Client({
  webSocketFactory: () => new SockJS(sockjsUrl) as unknown as WebSocket,
  reconnectDelay: 5000,
  onConnect: () => {
    stompClient.reconnectDelay = 5000 + Math.trunc(Math.random() * 1500)
    useUiStore.getState().setWsConnected(true)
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
  onDisconnect: () => {
    useUiStore.getState().setWsConnected(false)
    activeStompSubs.clear()
  },
  onStompError: (frame) => {
    console.error('[STOMP] broker error:', frame.headers['message'])
    useUiStore.getState().setWsConnected(false)
  },
  onWebSocketClose: () => {
    useUiStore.getState().setWsConnected(false)
  },
})

if (!env.useMock) {
  stompClient.activate()
}

/**
 * Subscribe to a STOMP topic.
 * In mock mode routes through in-memory mockTransport instead of real STOMP.
 * Returns an unsubscribe function — call it on component unmount.
 */
export function subscribe(topic: string, handler: SubscriptionHandler): () => void {
  if (env.useMock) {
    return mockSubscribe(topic, (raw) => {
      const envelope = parseEnvelope<string, unknown>(raw)
      if (envelope === null) return
      handler(envelope)
    })
  }

  if (!topicHandlers.has(topic)) {
    topicHandlers.set(topic, new Set())
  }
  const handlers = topicHandlers.get(topic)!
  handlers.add(handler)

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
