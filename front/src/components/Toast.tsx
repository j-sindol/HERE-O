import type { Toast as ToastModel } from '@/stores/uiStore'
import { useUiStore } from '@/stores/uiStore'

type Props = {
  toast: ToastModel
}

const VARIANT_CLASS: Record<ToastModel['variant'], string> = {
  success: 'border-status-clear/50 text-status-clear',
  error: 'border-status-fire/60 text-status-fire',
  info: 'border-border-strong text-text-primary',
  warning: 'border-status-warning/60 text-status-warning',
}

export function Toast({ toast }: Props) {
  const dismiss = useUiStore((s) => s.dismissToast)
  return (
    <div
      role="status"
      className={`anim-slide-in min-w-64 max-w-96 rounded-md border bg-surface-raised px-4 py-3 text-sm shadow-lg ${VARIANT_CLASS[toast.variant]}`}
    >
      <div className="flex items-start gap-3">
        <span className="flex-1 break-words">{toast.message}</span>
        <button
          type="button"
          onClick={() => dismiss(toast.id)}
          aria-label="닫기"
          className="text-text-muted hover:text-text-primary"
        >
          ×
        </button>
      </div>
    </div>
  )
}
