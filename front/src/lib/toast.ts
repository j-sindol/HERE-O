import { useUiStore } from '@/stores/uiStore'

export const toast = {
  success: (message: string) => useUiStore.getState().pushToast({ variant: 'success', message }),
  error: (message: string) => useUiStore.getState().pushToast({ variant: 'error', message }),
  info: (message: string) => useUiStore.getState().pushToast({ variant: 'info', message }),
  warning: (message: string) => useUiStore.getState().pushToast({ variant: 'warning', message }),
  dismiss: (id: string) => useUiStore.getState().dismissToast(id),
}
