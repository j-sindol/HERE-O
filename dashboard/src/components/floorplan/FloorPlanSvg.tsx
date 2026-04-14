import { useDashboardStore, type RoomState, type RoomVerdict } from '../../stores/dashboardStore'
import { MODULE_PLACEMENTS, ROOM_SCENE, type MountSurface, type RoomKey } from '../../constants/spatialLayout'

const SENSOR_FILL = {
  alive: 'var(--clear)',
  dead: 'var(--danger)',
} as const

const verdictFills: Record<RoomVerdict, string> = {
  clear: 'rgba(16,185,129,0.08)',
  not_clear: 'rgba(239,68,68,0.18)',
  unknown: 'rgba(100,116,139,0.10)',
}

const verdictColors: Record<RoomVerdict, string> = {
  clear: 'var(--clear)',
  not_clear: '#fca5a5',
  unknown: 'var(--unknown)',
}

const verdictIcons: Record<RoomVerdict, string> = {
  clear: '✓ CLEAR',
  not_clear: '⚠ NOT_CLEAR',
  unknown: '? UNKNOWN',
}

interface FloorPlanSvgProps {
  isDisaster: boolean
  onRoomClick?: (id: string) => void
}

export default function FloorPlanSvg({ isDisaster, onRoomClick }: FloorPlanSvgProps) {
  const rooms = useDashboardStore((state) => state.rooms)
  const sensorNodes = useDashboardStore((state) => state.sensorNodes)
  const roomA = rooms.find((room) => room.id === 'A') as RoomState
  const roomB = rooms.find((room) => room.id === 'B') as RoomState
  const roomC = rooms.find((room) => room.id === 'C') as RoomState

  return (
    <svg
      className="floorplan-svg"
      viewBox="0 0 800 520"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label={isDisaster ? '재난 상황의 방별 판정을 보여주는 평면도' : '평시 상태의 방별 현황을 보여주는 평면도'}
    >
      <defs>
        <pattern id="bpGrid2" width="20" height="20" patternUnits="userSpaceOnUse">
          <path d="M 20 0 L 0 0 0 20" fill="none" stroke="rgba(0,180,220,0.04)" strokeWidth="0.5" />
        </pattern>
        <pattern id="bpGridLg2" width="80" height="80" patternUnits="userSpaceOnUse">
          <path d="M 80 0 L 0 0 0 80" fill="none" stroke="rgba(0,180,220,0.07)" strokeWidth="0.5" />
        </pattern>
      </defs>

      <rect width="800" height="520" fill="var(--bg-deep)" />
      <rect width="800" height="520" fill="url(#bpGrid2)" />
      <rect width="800" height="520" fill="url(#bpGridLg2)" />
      <line x1="70" y1="42" x2="730" y2="42" className="dim-line" />
      <text x="400" y="38" textAnchor="middle" className="dim-text">12.0 m</text>
      {!isDisaster && (
        <>
          <line x1="42" y1="70" x2="42" y2="440" className="dim-line" />
          <text x="32" y="255" textAnchor="middle" className="dim-text" transform="rotate(-90,32,255)">7.0 m</text>
        </>
      )}

      <polygon
        className={`room-fill ${isDisaster ? 'is-interactive' : 'is-static'}${isDisaster && roomA.verdict === 'not_clear' ? ' room-alert-overlay' : ''}`}
        points="70,70 370,70 370,440 70,440"
        fill={isDisaster ? verdictFills[roomA.verdict] : 'rgba(16,185,129,0.06)'}
        onClick={isDisaster ? () => onRoomClick?.('A') : undefined}
      />
      <polygon
        className={`room-fill ${isDisaster ? 'is-interactive' : 'is-static'}${isDisaster && roomB.verdict === 'not_clear' ? ' room-alert-overlay' : ''}`}
        points="390,70 730,70 730,240 390,240"
        fill={isDisaster ? verdictFills[roomB.verdict] : 'rgba(16,185,129,0.06)'}
        onClick={isDisaster ? () => onRoomClick?.('B') : undefined}
      />
      <polygon
        className={`room-fill ${isDisaster ? 'is-interactive' : 'is-static'}${isDisaster && roomC.verdict === 'not_clear' ? ' room-alert-overlay' : ''}`}
        points="390,260 730,260 730,440 390,440"
        fill={isDisaster ? verdictFills[roomC.verdict] : 'rgba(16,185,129,0.06)'}
        onClick={isDisaster ? () => onRoomClick?.('C') : undefined}
      />

      <polyline className="room-wall-thick" points="70,70 730,70 730,440 70,440 70,70" />
      <line className="room-wall" x1="380" y1="70" x2="380" y2="440" />
      <line className="room-wall" x1="380" y1="250" x2="730" y2="250" />
      <line x1="380" y1="148" x2="380" y2="202" stroke="var(--bg-deep)" strokeWidth="5" />
      <line className="door-line" x1="380" y1="150" x2="420" y2="150" />
      <path d="M 420 150 A 40 40 0 0 1 380 190" className="door-arc" />
      <line x1="380" y1="318" x2="380" y2="372" stroke="var(--bg-deep)" strokeWidth="5" />
      <line className="door-line" x1="380" y1="370" x2="420" y2="370" />
      <path d="M 420 370 A 40 40 0 0 0 380 330" className="door-arc" />
      <line x1="498" y1="250" x2="562" y2="250" stroke="var(--bg-deep)" strokeWidth="5" />
      <line className="door-line" x1="500" y1="250" x2="500" y2="290" />
      <path d="M 500 290 A 40 40 0 0 0 540 250" className="door-arc" />

      <line x1="70" y1="350" x2="70" y2="410" stroke="var(--bg-deep)" strokeWidth="5" />
      <line className="door-line" x1="70" y1="352" x2="30" y2="352" strokeWidth="2.5" />
      <path d="M 30 352 A 40 40 0 0 0 70 392" className="door-arc" strokeWidth="2" />
      {isDisaster ? (
        <>
          <rect className="entrance-marker entrance-glow" x="15" y="340" width="55" height="80" rx="4" />
          <text x="42" y="395" textAnchor="middle" className="entrance-label">입구</text>
          <text x="42" y="408" textAnchor="middle" className="room-dim" fill="rgba(0,212,255,0.4)">현관</text>
          <path d="M 42 340 L 42 320 L 220 320" stroke="#fca5a5" strokeWidth="1.5" strokeDasharray="6 3" fill="none" opacity="0.4" />
          <polygon points="220,317 228,320 220,323" fill="#fca5a5" opacity="0.4" />
          <text x="130" y="314" textAnchor="middle" className="entrance-route-label">진입 경로</text>
        </>
      ) : (
        <>
          <rect className="entrance-marker entrance-glow" x="20" y="345" width="50" height="70" rx="4" />
          <text x="45" y="390" textAnchor="middle" className="entrance-label">입구</text>
          <text x="45" y="403" textAnchor="middle" className="room-dim" fill="rgba(0,212,255,0.4)">현관</text>
          <path d="M 10 380 L 30 380" className="entrance-arrow" />
          <polygon points="30,377 38,380 30,383" fill="var(--cyan)" opacity="0.5" />
        </>
      )}

      <line className="window-line" x1="70" y1="160" x2="70" y2="260" />
      <line className="window-line" x1="150" y1="70" x2="280" y2="70" />
      <line className="window-line" x1="500" y1="70" x2="640" y2="70" />
      <line className="window-line" x1="730" y1="300" x2="730" y2="400" />
      <rect className="furniture" x="100" y="280" width="120" height="40" rx="4" />
      <rect className="furniture" x="140" y="200" width="60" height="45" rx="2" />
      <rect className="furniture" x="100" y="100" width="80" height="8" rx="1" />
      <rect className="furniture" x="480" y="100" width="100" height="120" rx="4" />
      <rect className="furniture" x="700" y="90" width="20" height="80" rx="2" />
      <rect className="furniture" x="650" y="280" width="60" height="25" rx="2" />
      <rect className="furniture" x="450" y="330" width="70" height="50" rx="2" />
      <rect className="furniture" x="700" y="410" width="20" height="25" rx="2" />

      {(['A', 'B', 'C'] as RoomKey[]).flatMap((roomId) => {
        const modules = MODULE_PLACEMENTS.filter((module) => module.room === roomId)

        return modules.map((module) => {
          const sensorNode = sensorNodes.find((sensor) => sensor.id === module.id)
          const isAlive = !isDisaster || sensorNode?.status !== 'dead'
          const isCeiling = module.mountSurface === 'ceiling' || module.mountSurface === 'ceilingDrop'
          const radius = module.role === 'thru' ? 4 : module.role === 'special' ? 3.5 : 3
          const strokeColor = isAlive ? SENSOR_FILL.alive : SENSOR_FILL.dead

          const mountSurfaceShort: Record<MountSurface, string> = {
            ceiling: '천장',
            ceilingDrop: '천장↓',
            northWall: '북벽',
            southWall: '남벽',
            eastWall: '동벽',
            westWall: '서벽',
            entranceFrame: '현관프레임',
          }

          return (
            <g key={module.id}>
              {isCeiling && (
                <line
                  x1={module.svgX}
                  y1={module.svgY - radius - 1}
                  x2={module.svgX}
                  y2={module.svgY - radius - 5}
                  stroke={strokeColor}
                  strokeWidth="1"
                  strokeOpacity={isAlive ? 0.55 : 0.35}
                />
              )}
              {!isCeiling && (
                <line
                  x1={module.svgX - radius - 1}
                  y1={module.svgY}
                  x2={module.svgX - radius - 4}
                  y2={module.svgY}
                  stroke={strokeColor}
                  strokeWidth="1"
                  strokeOpacity={isAlive ? 0.55 : 0.35}
                />
              )}
              <circle
                cx={module.svgX}
                cy={module.svgY}
                r={radius}
                fill={isAlive ? SENSOR_FILL.alive : SENSOR_FILL.dead}
                opacity={isAlive ? 0.9 : 0.88}
              >
                <title>{`${isAlive ? 'alive' : 'dead'} · ${module.name} · ${module.description} · ${mountSurfaceShort[module.mountSurface]} · ${module.height.toFixed(1)}m${sensorNode ? ` · RSSI ${sensorNode.telemetry.rssiDbm} dBm · packet ${sensorNode.telemetry.packetHealth.toFixed(2)}` : ''}`}</title>
              </circle>
            </g>
          )
        })
      })}

      {isDisaster ? (
        <>
          <text x="220" y="210" textAnchor="middle" className="room-label" fill={verdictColors[roomA.verdict]}>거실 (A)</text>
          <text x="220" y="228" textAnchor="middle" className="room-status-text" fill={verdictColors[roomA.verdict]}>{verdictIcons[roomA.verdict]}</text>
          <text x="220" y="245" textAnchor="middle" className="room-dim" fill="rgba(0,180,220,0.25)">{`${ROOM_SCENE.A.areaLabel} · ${ROOM_SCENE.A.sizeLabel}`}</text>
          {roomA.info.map((line, index) => (
            <text key={`a-${index}`} x="140" y={280 + index * 14} textAnchor="start" className="svg-note-secondary">{line}</text>
          ))}
          <text x="140" y={280 + roomA.info.length * 14 + 3} textAnchor="start" className="svg-note-critical">→ 진입 우선 검토</text>

          <text x="560" y="150" textAnchor="middle" className="room-label">안방 (B)</text>
          <text x="560" y="168" textAnchor="middle" className="room-status-text" fill={verdictColors[roomB.verdict]}>{verdictIcons[roomB.verdict]}</text>
          <text x="560" y="185" textAnchor="middle" className="room-dim" fill="rgba(0,180,220,0.25)">{`${ROOM_SCENE.B.areaLabel} · ${ROOM_SCENE.B.sizeLabel}`}</text>
          {roomB.info.map((line, index) => (
            <text key={`b-${index}`} x="450" y={202 + index * 14} textAnchor="start" className="svg-note-dim">{line}</text>
          ))}

          <text x="560" y="345" textAnchor="middle" className="room-label" fill="var(--text-secondary)">부엌 (C)</text>
          <text x="560" y="363" textAnchor="middle" className="room-status-text" fill={verdictColors[roomC.verdict]}>{verdictIcons[roomC.verdict]}</text>
          <text x="560" y="380" textAnchor="middle" className="room-dim" fill="rgba(0,180,220,0.25)">{`${ROOM_SCENE.C.areaLabel} · ${ROOM_SCENE.C.sizeLabel}`}</text>
          {roomC.info.map((line, index) => (
            <text key={`c-${index}`} x="470" y={405 + index * 14} textAnchor="start" className="svg-note-dim">{line}</text>
          ))}
        </>
      ) : (
        <>
          <text x="220" y="250" textAnchor="middle" className="room-label">거실 (A)</text>
          <text x="220" y="268" textAnchor="middle" className="room-sublabel">clear · 0.87</text>
          <text x="180" y="420" textAnchor="middle" className="room-dim">{`${ROOM_SCENE.A.areaLabel} · ${ROOM_SCENE.A.sizeLabel}`}</text>
          <circle cx="185" cy="243" r="4" fill="var(--clear)" opacity="0.7" />

          <text x="560" y="160" textAnchor="middle" className="room-label">안방 (B)</text>
          <text x="560" y="178" textAnchor="middle" className="room-sublabel">clear · 0.91</text>
          <text x="640" y="225" textAnchor="middle" className="room-dim">{`${ROOM_SCENE.B.areaLabel} · ${ROOM_SCENE.B.sizeLabel}`}</text>
          <circle cx="525" cy="153" r="4" fill="var(--clear)" opacity="0.7" />

          <text x="560" y="355" textAnchor="middle" className="room-label">부엌 (C)</text>
          <text x="560" y="373" textAnchor="middle" className="room-sublabel">clear · 0.85</text>
          <text x="640" y="425" textAnchor="middle" className="room-dim">{`${ROOM_SCENE.C.areaLabel} · ${ROOM_SCENE.C.sizeLabel}`}</text>
          <circle cx="525" cy="348" r="4" fill="var(--clear)" opacity="0.7" />
        </>
      )}

      <rect x="350" y="455" width="100" height="22" rx="4" fill="rgba(0,212,255,0.08)" stroke="rgba(0,212,255,0.2)" strokeWidth="1" />
      <text x="400" y="470" textAnchor="middle" className="svg-gateway-label">🔹 게이트웨이</text>
      <g transform="translate(10, 488)">
        <line x1="0" y1="8" x2="0" y2="2" stroke="rgba(0,180,220,0.45)" strokeWidth="1" />
        <circle cx="0" cy="10" r="2.5" fill="var(--clear)" opacity="0.75" />
        <text x="7" y="13" className="svg-compass-label" style={{ fontSize: 8, fill: 'rgba(0,180,220,0.4)' }}>천장 센서</text>
        <line x1="68" y1="10" x2="61" y2="10" stroke="rgba(0,180,220,0.45)" strokeWidth="1" />
        <circle cx="70" cy="10" r="2.5" fill="var(--clear)" opacity="0.75" />
        <text x="78" y="13" className="svg-compass-label" style={{ fontSize: 8, fill: 'rgba(0,180,220,0.4)' }}>벽 센서</text>
      </g>
      {isDisaster ? (
        <g transform="translate(760,490)">
          <text x="0" y="-2" textAnchor="middle" className="svg-compass-label">N</text>
        </g>
      ) : (
        <g transform="translate(760,490)">
          <text x="0" y="-2" textAnchor="middle" className="svg-compass-label">N</text>
          <line x1="0" y1="2" x2="0" y2="14" className="svg-compass-line" />
          <polygon points="0,2 -3,8 3,8" className="svg-compass-arrow" />
        </g>
      )}
    </svg>
  )
}
