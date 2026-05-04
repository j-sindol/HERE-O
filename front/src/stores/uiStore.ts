import { create } from 'zustand'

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
}))
