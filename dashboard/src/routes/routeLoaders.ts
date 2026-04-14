export function loadDisasterDashboard() {
  return import('./DisasterDashboard')
}

export function loadDrillDownView() {
  return import('./DrillDownView')
}

export function preloadDrillDownView() {
  return loadDrillDownView()
}
