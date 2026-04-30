// Shared in-memory pub/sub registry for mock STOMP transport.
// stompClient.ts subscribes here, stompMockBroker.ts publishes here.
// No circular dependency since this module imports nothing from either side.

type MsgHandler = (raw: string) => void

export const mockRegistry = new Map<string, Set<MsgHandler>>()

export function mockSubscribe(topic: string, handler: MsgHandler): () => void {
  if (!mockRegistry.has(topic)) mockRegistry.set(topic, new Set())
  mockRegistry.get(topic)!.add(handler)
  return () => {
    mockRegistry.get(topic)?.delete(handler)
    if (mockRegistry.get(topic)?.size === 0) mockRegistry.delete(topic)
  }
}

export function mockPublish(topic: string, raw: string): void {
  mockRegistry.get(topic)?.forEach((h) => h(raw))
}
