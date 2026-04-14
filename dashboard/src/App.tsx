import { Suspense, lazy } from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'
import Header from './components/layout/Header'
import DisasterSessionLayout from './components/layout/DisasterSessionLayout'
import NormalDashboard from './routes/NormalDashboard'
import { loadDisasterDashboard, loadDrillDownView } from './routes/routeLoaders'

const DisasterDashboard = lazy(loadDisasterDashboard)
const DrillDownView = lazy(loadDrillDownView)

function RouteFallback() {
  return (
    <div className="glass route-loading" role="status" aria-live="polite">
      화면 불러오는 중…
    </div>
  )
}

function App() {
  return (
    <div className="app">
      <Header />
      <main id="main-content" className="app-main">
        <Suspense fallback={<RouteFallback />}>
          <Routes>
            <Route path="/" element={<NormalDashboard />} />
            <Route element={<DisasterSessionLayout />}>
              <Route path="/disaster" element={<DisasterDashboard />} />
              <Route path="/drill" element={<DrillDownView />} />
              <Route path="/drill/:roomId" element={<DrillDownView />} />
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </Suspense>
      </main>
      <footer className="app-footer">
        Phase A 시안 · edge→중앙 서버→태블릿 릴레이 아키텍처 · 데이터: API-명세서.md §4
      </footer>
    </div>
  )
}

export default App
