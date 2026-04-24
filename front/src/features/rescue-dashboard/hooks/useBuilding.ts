import { useDashboardStore } from '../stores/dashboardStore'

// Safe to call only after status === 'success' (i.e. inside RescueDashboard children)
export function useBuilding() {
  return useDashboardStore((s) => s.building!)
}

export function useAlerts() {
  return useDashboardStore((s) => s.alerts)
}
