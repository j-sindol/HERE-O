import { useNavigate } from 'react-router-dom'
import FloorPlanSvg from '../components/floorplan/FloorPlanSvg'
import { useDashboardStore } from '../stores/dashboardStore'

export default function NormalDashboard() {
  const navigate = useNavigate()
  const sensorNodes = useDashboardStore((state) => state.sensorNodes)
  const moduleAlive = useDashboardStore((state) => state.moduleAlive)
  const moduleTotal = useDashboardStore((state) => state.moduleTotal)
  const weakestRssiDbm = useDashboardStore((state) => state.weakestRssiDbm)

  const handleTrigger = () => {
    navigate('/disaster')
  }

  return (
    <section className="screen-enter">
      <div className="status-bar">
        <div className="status-dot" />
        <span className="text-strong">시스템 정상</span>
        <span className="panel-meta mono">
          sess_abc · heartbeat 24s ago
        </span>
        <span className="glass-lite mono status-chip-inline">
          duty: <span className="text-clear">SLEEPING</span> · <span className="text-dim">edge-only</span>
        </span>
      </div>

      <div className="normal-grid">
        <div className="glass" style={{ padding: 14 }}>
          <div className="panel-header">
            <span className="panel-title">평면도</span>
            <span className="panel-meta mono">
              3LDK · 24 modules · edge 게이트웨이
            </span>
          </div>
          <div className="floorplan-container">
            <FloorPlanSvg isDisaster={false} />
          </div>
        </div>

        <div className="stack-col">
          <div className="glass module-panel">
            <h3>모듈 생존</h3>
            <div className="module-count">
              <span className="alive">{moduleAlive}</span>
              <span className="total"> / {moduleTotal}</span>
            </div>
            <div className="panel-note mono">
              weakest RSSI {weakestRssiDbm} dBm
            </div>
            <div className="module-dots">
              {sensorNodes.map((sensor) => (
                <div key={sensor.id} className={`module-dot${sensor.status === 'dead' ? ' dead' : ''}`} title={`${sensor.name} · RSSI ${sensor.telemetry.rssiDbm} dBm`} />
              ))}
            </div>
          </div>

          <div className="info-row normal-info-row">
            <div className="glass-lite info-card">
              <div className="label">Baseline</div>
              <div className="value" style={{ color: 'var(--clear)' }}>learned</div>
              <div className="sub">82% 완료</div>
            </div>
            <div className="glass-lite info-card">
              <div className="label">Self-check</div>
              <div className="value">24s</div>
              <div className="sub">60s heartbeat</div>
            </div>
          </div>

          <div className="glass-lite status-meta-card">
            <div className="status-meta-title">
              주민 앱 뷰 · <span className="text-cyan">edge-only</span> 모드
            </div>
            <div className="status-meta-copy">평시에는 외부 송신 없음.</div>
            <div className="status-meta-copy">시스템이 edge에서 조용히 동작 중.</div>
          </div>
        </div>
      </div>

      <div className="trigger-area">
        <div className="trigger-caption">시연 · 화재경보기 트리거 시뮬레이션</div>
        <button type="button" className="trigger-btn" onClick={handleTrigger} aria-label="화재 트리거 시뮬레이션 시작">
          🔥 화재 발생 — 재난 모드 전환
        </button>
        <div className="trigger-footnote mono">
          트리거 → GW wake → 중앙 서버 세션 생성 → 소방관 태블릿 알림 (≤500ms)
        </div>
      </div>
    </section>
  )
}
