import { STATUS } from '../constants/status'
import type { Floor, Room } from '../types'

type Props = {
  floor: Floor
  onSelect: (room: Room) => void
  selected?: Room | null
  showProb?: boolean
  showSignal?: boolean
}

function pulseClass(status: Room['status']) {
  if (status === 'critical') return 'pulse-critical'
  if (status === 'person') return 'pulse-person'
  if (status === 'fire') return 'pulse-fire'
  return ''
}

export function FloorPlan({
  floor,
  onSelect,
  selected,
  showProb = true,
  showSignal = true,
}: Props) {
  const svgW = 800
  const svgH = 460

  return (
    <svg viewBox={`0 0 ${svgW} ${svgH}`} className="h-full w-full">
      <defs>
        <pattern id="fp-grid" width="40" height="40" patternUnits="userSpaceOnUse">
          <path d="M 40 0 L 0 0 0 40" fill="none" stroke="#0F1828" strokeWidth="0.5" />
        </pattern>
        <filter id="fp-glowY" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="4" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <filter id="fp-glowO" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="6" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <filter id="fp-glowR" x="-20%" y="-20%" width="140%" height="140%">
          <feGaussianBlur stdDeviation="3" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      <rect width={svgW} height={svgH} fill="url(#fp-grid)" />
      <rect
        x={8}
        y={43}
        width={784}
        height={414}
        fill="none"
        stroke="#1A2D42"
        strokeWidth={2}
        rx={2}
      />

      {floor.rooms.map((r) => {
        const s = STATUS[r.status]
        const isSelected = selected?.id === r.id
        const isCorridor = r.type === 'corridor'
        const isStair = r.type === 'stair'
        const filter =
          r.status === 'critical'
            ? 'url(#fp-glowO)'
            : r.status === 'person'
              ? 'url(#fp-glowY)'
              : r.status === 'fire'
                ? 'url(#fp-glowR)'
                : undefined

        return (
          <g
            key={r.id}
            onClick={() => !isCorridor && !isStair && onSelect(r)}
            style={{ cursor: isCorridor || isStair ? 'default' : 'pointer' }}
          >
            <rect
              x={r.x}
              y={r.y}
              width={r.w}
              height={r.h}
              fill={s.fill}
              stroke={s.stroke}
              strokeWidth={isSelected ? 2 : 1}
              rx={1}
              className={pulseClass(r.status)}
              filter={filter}
              opacity={isSelected ? 1 : 0.9}
            />
            {isSelected && (
              <rect
                x={r.x}
                y={r.y}
                width={r.w}
                height={r.h}
                fill="none"
                stroke={s.stroke}
                strokeWidth={2}
                rx={1}
                opacity={0.6}
              />
            )}

            {r.status === 'unknown' && (
              <g opacity={0.3}>
                {Array.from({ length: 20 }, (_, i) => (
                  <line
                    key={i}
                    x1={r.x + i * 20 - r.h}
                    y1={r.y}
                    x2={r.x + i * 20}
                    y2={r.y + r.h}
                    stroke="#4A4A6A"
                    strokeWidth={1}
                  />
                ))}
              </g>
            )}

            {!isCorridor && (
              <text
                x={r.x + 8}
                y={r.y + 16}
                fontSize={10}
                fontWeight={600}
                fill={isStair ? '#3A5068' : s.color}
                fontFamily="JetBrains Mono, monospace"
                opacity={0.9}
              >
                {r.label}
              </text>
            )}

            {isCorridor && (
              <text
                x={r.x + r.w / 2}
                y={r.y + r.h / 2 + 4}
                fontSize={9}
                fontWeight={700}
                fill="#1E3048"
                textAnchor="middle"
                letterSpacing="3"
                fontFamily="JetBrains Mono, monospace"
              >
                {r.label}
              </text>
            )}

            {r.type === 'room' && (r.personProb ?? 0) > 0.1 && (
              <g filter={r.status === 'critical' ? 'url(#fp-glowO)' : 'url(#fp-glowY)'}>
                <ellipse
                  cx={r.x + r.w / 2}
                  cy={r.y + r.h / 2 + 10}
                  rx={Math.min(r.w, r.h) * 0.28}
                  ry={Math.min(r.w, r.h) * 0.2}
                  fill={r.status === 'critical' ? 'rgba(255,107,0,.2)' : 'rgba(246,201,14,.18)'}
                  stroke={r.status === 'critical' ? '#FF6B00' : '#F6C90E'}
                  strokeWidth={0.8}
                  strokeDasharray="3,2"
                />
                <circle
                  cx={r.x + r.w / 2}
                  cy={r.y + r.h / 2 + 10}
                  r={5}
                  fill={r.status === 'critical' ? '#FF6B00' : '#F6C90E'}
                />
                <circle
                  cx={r.x + r.w / 2}
                  cy={r.y + r.h / 2 + 4}
                  r={3}
                  fill={r.status === 'critical' ? '#FF6B00' : '#F6C90E'}
                />
                {(r.personCount ?? 0) > 1 && (
                  <text
                    x={r.x + r.w / 2 + 10}
                    y={r.y + r.h / 2 + 12}
                    fontSize={11}
                    fontWeight={700}
                    fill={r.status === 'critical' ? '#FF6B00' : '#F6C90E'}
                  >
                    ×{r.personCount}
                  </text>
                )}
                {showProb && (
                  <text
                    x={r.x + r.w / 2}
                    y={r.y + r.h - 14}
                    fontSize={9}
                    fontWeight={600}
                    fill={r.status === 'critical' ? '#FF6B00' : '#F6C90E'}
                    textAnchor="middle"
                    fontFamily="JetBrains Mono, monospace"
                  >
                    {Math.round((r.personProb ?? 0) * 100)}%
                  </text>
                )}
              </g>
            )}

            {r.type === 'room' && r.fireRisk === 'HIGH' && (
              <g className="pulse-fire">
                <text x={r.x + r.w - 16} y={r.y + 20} fontSize={13} textAnchor="middle">
                  🔥
                </text>
              </g>
            )}

            {r.type === 'room' && showSignal && r.signal > 0 && (
              <text
                x={r.x + r.w - 6}
                y={r.y + r.h - 6}
                fontSize={8}
                fill="#2A3A52"
                textAnchor="end"
                fontFamily="JetBrains Mono, monospace"
              >
                {r.signal}%
              </text>
            )}

            {r.type === 'room' && r.signal === 0 && (
              <text
                x={r.x + r.w - 10}
                y={r.y + r.h - 8}
                fontSize={10}
                fill="#3A3A5A"
                textAnchor="end"
              >
                ✕
              </text>
            )}

            {r.priority && (
              <g>
                <rect
                  x={r.x + r.w - 30}
                  y={r.y + 6}
                  width={24}
                  height={14}
                  rx={3}
                  fill={
                    r.status === 'critical' ? 'rgba(255,107,0,.9)' : 'rgba(246,201,14,.9)'
                  }
                />
                <text
                  x={r.x + r.w - 18}
                  y={r.y + 16}
                  fontSize={8}
                  fontWeight={700}
                  fill="#090D18"
                  textAnchor="middle"
                >
                  P{r.priority}
                </text>
              </g>
            )}
          </g>
        )
      })}

      {floor.teams.map((t) => (
        <g key={t.id}>
          <circle
            cx={t.x}
            cy={t.y}
            r={14}
            fill="rgba(78,136,246,.2)"
            stroke="#4E88F6"
            strokeWidth={1.5}
          />
          <circle cx={t.x} cy={t.y} r={5} fill="#4E88F6" />
          <text
            x={t.x}
            y={t.y + 22}
            fontSize={9}
            fontWeight={700}
            fill="#4E88F6"
            textAnchor="middle"
            fontFamily="JetBrains Mono, monospace"
          >
            {t.label}
          </text>
        </g>
      ))}

      <g transform="translate(770,28)">
        <text
          fontSize={9}
          fontWeight={700}
          fill="#2A3A52"
          textAnchor="middle"
          fontFamily="JetBrains Mono, monospace"
        >
          N
        </text>
      </g>
      <line x1={770} y1={30} x2={770} y2={40} stroke="#1A2D42" strokeWidth={1.5} />
    </svg>
  )
}

export function FloorPlanLegend() {
  const items = [
    { color: '#FF6B00', label: 'CRITICAL' },
    { color: '#F6C90E', label: 'DETECTED' },
    { color: '#FF4444', label: 'NO ENTRY' },
    { color: '#4DD0A0', label: 'CLEAR' },
    { color: '#4A5568', label: 'NO SIGNAL' },
  ]
  return (
    <div className="absolute bottom-3 left-4 flex gap-3">
      {items.map((l) => (
        <div key={l.label} className="flex items-center gap-1.5 text-[10px] text-[#3A4558]">
          <div
            className="h-2 w-2 rounded-[2px]"
            style={{ background: `${l.color}44`, border: `1px solid ${l.color}` }}
          />
          {l.label}
        </div>
      ))}
    </div>
  )
}
