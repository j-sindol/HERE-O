import { useEffect } from 'react'
import { Toast } from '@/components/Toast'
import { useUiStore } from '@/stores/uiStore'

const AUTO_DISMISS_MS = 4000

export function ToastViewport() {
  const toasts = useUiStore((s) => s.toasts)
  const dismiss = useUiStore((s) => s.dismissToast)

  useEffect(() => {
    if (toasts.length === 0) return
    const timers = toasts.map((t) => window.setTimeout(() => dismiss(t.id), AUTO_DISMISS_MS))
    return () => {
      timers.forEach((id) => window.clearTimeout(id))
    }
  }, [toasts, dismiss])

  return (
    <div className="pointer-events-none fixed top-4 right-4 z-50 flex flex-col gap-2">
      {toasts.map((t) => (
        <div key={t.id} className="pointer-events-auto">
          <Toast toast={t} />
        </div>
      ))}
    </div>
  )
}
