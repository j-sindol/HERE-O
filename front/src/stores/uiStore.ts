import { create } from 'zustand'
import { env } from '@/lib/env'

export type ToastVariant = 'success' | 'error' | 'info' | 'warning'

export type Toast = {
  id: string
  variant: ToastVariant
  message: string
}

type UiState = {
  toasts: Toast[]
  pushToast: (toast: Omit<Toast, 'id'>) => string
  dismissToast: (id: string) => void
  /** STOMP WebSocket 연결 상태. mock 모드에서는 항상 true. */
  wsConnected: boolean
  setWsConnected: (connected: boolean) => void
}

let toastSeq = 0

export const useUiStore = create<UiState>((set) => ({
  toasts: [],
  pushToast: ({ variant, message }) => {
    const id = `t-${Date.now()}-${++toastSeq}`
    set((state) => ({ toasts: [...state.toasts, { id, variant, message }] }))
    return id
  },
  dismissToast: (id) => set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) })),
  wsConnected: env.useMock,
  setWsConnected: (connected) => set({ wsConnected: connected }),
}))
