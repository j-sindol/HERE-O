import { setupWorker } from 'msw/browser'
import { handlers } from './handlers'
import { loadSeed } from './fixtures/seed'
import { startMockBroker } from './stompMockBroker'

export const worker = setupWorker(...handlers)

export async function startMockWorker() {
  loadSeed()
  await worker.start({
    onUnhandledRequest: 'bypass',
    serviceWorker: { url: '/mockServiceWorker.js' },
  })
  startMockBroker()
  console.info('[MSW] Mock worker + STOMP broker started')
}
