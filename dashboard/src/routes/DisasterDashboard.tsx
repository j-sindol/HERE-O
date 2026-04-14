import { useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import FloorPlanSvg from '../components/floorplan/FloorPlanSvg'
import { preloadDrillDownView } from './routeLoaders'
import { useDashboardStore } from '../stores/dashboardStore'

function formatTime(seconds: number) {
  return `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(seconds % 60).padStart(2, '0')}`
}

export default function DisasterDashboard() {
  const navigate = useNavigate()
  const { elapsedSeconds, rooms, sensorNodes, timeline, moduleAlive, moduleTotal, resetDisaster } = useDashboardStore()

  useEffect(() => {
    void preloadDrillDownView()
  }, [])

  const roomA = rooms.find((room) => room.id === 'A')!
  const roomB = rooms.find((room) => room.id === 'B')!
  const roomC = rooms.find((room) => room.id === 'C')!
  const projectedAlive = Math.max(moduleAlive - 6, 0)
  const priorities = roomB.verdict === 'not_clear'
    ? [
        { rank: 1, label: '방 A', note: '재실자 가능성', tone: 'danger' },
        { rank: 2, label: '방 B', note: '재실자 진입', tone: 'danger' },
        { rank: 3, label: '방 C', note: '데이터 부족', tone: 'unknown' },
      ]
    : [
        { rank: 1, label: '방 A', note: '재실자 가능성', tone: 'danger' },
        { rank: 2, label: '방 C', note: '데이터 부족', tone: 'unknown' },
        { rank: 3, label: '방 B', note: '후순위', tone: 'clear' },
      ]

  const handleEnd = () => {
    resetDisaster()
    navigate('/')
  }

  const handleDrill = (roomId: string) => {
    navigate(`/drill/${roomId}`)
  }

  return (
    <section className="screen-enter">
      <div className="glass disaster-header">
        <div className="disaster-title">
          <div className="stream-dot" />
          재난 모드 · 화재 대응
        </div>
        <div className="disaster-sub">소방관 태블릿 · 중앙 서버 경유 접속 · 트리거: fire_alarm</div>
        <div className="conn-chain">
          <span className="conn-node active">📱 태블릿</span>
          <span className="conn-link">←WSS→</span>
          <span className="conn-node active">🏢 중앙 서버</span>
          <span className="conn-link">←tunnel→</span>
          <span className="conn-node active">🏠 게이트웨이</span>
          <span className="connection-ok">● 연결 정상</span>
        </div>
        <div className="disaster-stats">
          <div className="disaster-stat">
            <div className="label">경과 시간</div>
            <div className="value time">{formatTime(elapsedSeconds)}</div>
          </div>
          <div className="disaster-stat">
            <div className="label">토큰 남음</div>
            <div className="value metric-value-sm">1h 59m</div>
          </div>
          <div className="disaster-stat">
            <div className="label">모듈</div>
            <div className="value metric-value-sm">
              <span style={{ color: moduleAlive >= 20 ? 'var(--clear)' : moduleAlive >= 16 ? 'var(--warning)' : 'var(--danger)' }}>
                {moduleAlive}
              </span>
              <span style={{ color: 'var(--text-dim)' }}>/{moduleTotal}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="disaster-grid">
        <div className="stack-col">
          <div className="glass" style={{ padding: 14, position: 'relative' }}>
            <div className="panel-header">
              <span className="panel-title">방별 판정 (Layer D)</span>
              <div className="legend-row">
                <span className="legend-item">
                  <span className="legend-dot legend-dot-clear" />clear
                </span>
                <span className="legend-item">
                  <span className="legend-dot legend-dot-danger" />not_clear
                </span>
                <span className="legend-item">
                  <span className="legend-dot legend-dot-unknown" />unknown
                </span>
              </div>
            </div>
            <div className="floorplan-container">
              <FloorPlanSvg isDisaster={true} onRoomClick={handleDrill} />
              <div className="scanline-overlay" />
            </div>
            <div className="helper-note">
              방 클릭 → 3D heatmap + Layer 상세 · edge 계산 결과 릴레이
            </div>
          </div>

          <div className="glass disaster-modules">
            <h4>모듈 생존 현황</h4>
            {[roomA, roomB, roomC].map((room) => (
              <div key={room.id} className="module-status-row">
                <span style={{ color: room.modules.alive >= 7 ? 'var(--clear)' : room.modules.alive >= 5 ? 'var(--warning)' : 'var(--danger)', minWidth: 30 }}>
                  {room.id}방
                </span>
                <div className="module-bar">
                  <div
                    className="module-bar-fill"
                    style={{
                      width: `${(room.modules.alive / room.modules.total) * 100}%`,
                      background: room.modules.alive >= 7 ? 'var(--clear)' : room.modules.alive >= 5 ? 'var(--warning)' : 'var(--danger)',
                    }}
                  />
                </div>
                <span style={{ minWidth: 40, textAlign: 'right' }}>{room.modules.alive}/{room.modules.total}</span>
              </div>
            ))}
            <div className="module-dots" style={{ marginTop: 8 }}>
              {sensorNodes.map((sensor) => (
                <div
                  key={sensor.id}
                  className={`module-dot${sensor.status === 'dead' ? ' dead' : ''}`}
                  title={`${sensor.name} · ${sensor.status} · RSSI ${sensor.telemetry.rssiDbm} dBm`}
                />
              ))}
            </div>
            <div className="projected-alive mono">
              예상 60초 후: <span className="projected-alive-value">{projectedAlive}</span>/{moduleTotal} 생존
            </div>
          </div>
        </div>

        <div className="stack-col">
          <div className="glass timeline">
            <h3>이벤트 타임라인</h3>
            <ul className="timeline-list" role="log" aria-live="polite" aria-relevant="additions text">
              {timeline.map((event) => (
                <li key={event.id} className="timeline-item">
                  <div className="timeline-dot" style={{ background: event.dotColor }} />
                  <div>
                    <div className="timeline-time" style={{ color: event.textColor }}>{event.time}</div>
                    <div className="timeline-desc">{event.desc}</div>
                  </div>
                </li>
              ))}
            </ul>

            <div className="priority-section">
              <div className="priority-title">소방관 진입 우선순위</div>
              {priorities.map((priority) => (
                <div key={priority.rank} className="priority-item">
                  <div
                    className="priority-rank"
                    style={{
                      background:
                        priority.tone === 'danger'
                          ? 'var(--danger-bg)'
                          : priority.tone === 'clear'
                            ? 'var(--clear-bg)'
                            : 'var(--unknown-bg)',
                      color:
                        priority.tone === 'danger'
                          ? '#fca5a5'
                          : priority.tone === 'clear'
                            ? '#6ee7b7'
                            : 'var(--text-secondary)',
                    }}
                  >
                    {priority.rank}
                  </div>
                  <span
                    style={{
                      color:
                        priority.tone === 'danger'
                          ? '#fca5a5'
                          : priority.tone === 'clear'
                            ? 'var(--clear)'
                            : 'var(--text-primary)',
                      fontWeight: priority.tone === 'danger' ? 600 : 400,
                    }}
                  >
                    {priority.label}
                  </span>
                  <span className="priority-note">{priority.note}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="glass disaster-footer">
            <span className="mono footer-session">Firefighter 세션 · 중앙 서버 릴레이 · P6 감사 로그</span>
            <div className="end-methods">
              <span>명시적 종료</span>
              <span>토큰 2h 만료</span>
              <span>Heartbeat 끊김</span>
            </div>
            <button type="button" className="end-btn" onClick={handleEnd}>재난 종료 (세션 삭제)</button>
          </div>
        </div>
      </div>
    </section>
  )
}
