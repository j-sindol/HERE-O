import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router-dom'
import { router } from '@/app/router'
import { ToastViewport } from '@/components/ToastViewport'
import { env } from '@/lib/env'
import './index.css'

async function bootstrap() {
  if (env.useMock) {
    const { startMockWorker } = await import('@/mocks/browser')
    await startMockWorker()
  }

  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <RouterProvider router={router} />
      <ToastViewport />
    </StrictMode>,
  )
}

bootstrap()
