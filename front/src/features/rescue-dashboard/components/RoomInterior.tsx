import { useEffect, useState } from 'react'
import { STATUS } from '../constants/status'
import { LAYOUTS } from '../data/roomLayouts'
import type { Floor, Room } from '../types'

type Props = {
  room: Room
  floor: Floor
}

export function RoomInterior({ room, floor }: Props) {
  const [tick, setTick] = useState(0)
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), 80)
    return () => clearInterval(id)
  }, [])

  const layout = LAYOUTS[room.layout || 'utility'] || LAYOUTS.utility
  const CELL = 64
  const W = layout.cols * CELL
  const H = layout.rows * CELL
  const PAD = 20
  const s = STATUS[room.status]
  const animZones = (room.zones || []).map((z) => ({
    ...z,
    cx: z.cx + Math.sin(tick * 0.05 + z.id.charCodeAt(1)) * 0.01,
    cy: z.cy + Math.cos(tick * 0.05 + z.id.charCodeAt(1)) * 0.01,
  }))

  function zoneFill() {
    if (room.status === 'fire') return 'rgba(255,68,68,0.18)'
    if (room.status === 'critical') return 'rgba(255,107,0,0.16)'
    if (room.status === 'unknown') return 'rgba(60,60,90,0.35)'
    return 'rgba(15,30,56,0.5)'
  }

  return (
    <div className="anim-fade-in flex h-full flex-1 flex-col overflow-hidden">
      <div className="flex flex-shrink-0 flex-wrap items-center gap-3.5 border-b border-[#1A2438] bg-[#0C1220] px-5 py-2.5">
        <div>
          <div className="flex items-baseline gap-2.5">
            <span className="text-[22px] font-bold tracking-wide text-[#E8EDF5]">
              {room.name}
            </span>
            <span className="text-[14px] text-[#8A9AB8]">
              {floor.label} · {floor.name}
            </span>
          </div>
          <div className="mt-0.5 font-mono text-[11px] text-[#8A9AB8]">
            WiFi-CSI 신호 분석 결과 · 레이아웃 타입: {room.layout}
          </div>
        </div>
        <div className="flex-1" />
        <div
          className="flex items-center gap-2 px-3.5 py-1.5"
          style={{ background: `${s.color}18`, border: `1px solid ${s.color}` }}
        >
          <div
            className={`h-[7px] w-[7px] rounded-full ${room.status !== 'clear' ? 'blink-dot' : ''}`}
            style={{ background: s.color }}
          />
          <span
            className="text-[14px] font-bold tracking-wider"
            style={{ color: s.color }}
          >
            {s.label}
          </span>
        </div>
        {(room.occupants ?? 0) > 0 && (
          <div
            className="flex items-center gap-1.5 px-3 py-1.5"
            style={{
              background: 'rgba(246,201,14,.1)',
              border: '1px solid #F6C90E',
            }}
          >
            <svg width={12} height={17} viewBox="0 0 10 14">
              <circle cx={5} cy={3} r={2.8} fill="#F6C90E" />
              <path d="M1 13 Q1 7 5 7 Q9 7 9 13" fill="#F6C90E" />
            </svg>
            <span className="font-mono text-[14px] font-bold text-[#F6C90E]">
              {room.occupants}명 감지
            </span>
          </div>
        )}
      </div>

      <div className="flex flex-1 items-center justify-center overflow-auto bg-[#090D18] p-5">
        <div className="flex flex-col items-center gap-4">
          <svg
            width={W + PAD * 2}
            height={H + PAD * 2}
            viewBox={`0 0 ${W + PAD * 2} ${H + PAD * 2}`}
            style={{ maxWidth: '100%', maxHeight: 'calc(100vh - 360px)' }}
          >
            <defs>
              <filter id="int-glowY" x="-50%" y="-50%" width="200%" height="200%">
                <feGaussianBlur stdDeviation={7} result="b" />
                <feMerge>
                  <feMergeNode in="b" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
              <radialGradient id="int-fire-halo" cx="50%" cy="50%" r="50%">
                <stop offset="0%" stopColor="#FF4444" stopOpacity={0.45} />
                <stop offset="100%" stopColor="#FF6B00" stopOpacity={0} />
              </radialGradient>
              <pattern
                id="int-hatch"
                patternUnits="userSpaceOnUse"
                width={8}
                height={8}
                patternTransform="rotate(45)"
              >
                <line
                  x1={0}
                  y1={0}
                  x2={0}
                  y2={8}
                  stroke="#4A4A6A"
                  strokeWidth={2}
                  opacity={0.5}
                />
              </pattern>
            </defs>

            <rect
              x={PAD - 3}
              y={PAD - 3}
              width={W + 6}
              height={H + 6}
              fill="none"
              stroke="#1A2D42"
              strokeWidth={2.5}
            />

            {layout.zones.map((z) => {
              const x = PAD + z.x * CELL
              const y = PAD + z.y * CELL
              const zw = z.w * CELL
              const zh = z.h * CELL
              return (
                <g key={z.id}>
                  <rect
                    x={x + 1}
                    y={y + 1}
                    width={zw - 2}
                    height={zh - 2}
                    fill={zoneFill()}
                    stroke={`${s.stroke}88`}
                    strokeWidth={1}
                  />
                  {room.status === 'unknown' && (
                    <rect
                      x={x + 1}
                      y={y + 1}
                      width={zw - 2}
                      height={zh - 2}
                      fill="url(#int-hatch)"
                      opacity={0.6}
                    />
                  )}
                  {(room.status === 'fire' || room.status === 'critical') && (
                    <rect
                      x={x + 1}
                      y={y + 1}
                      width={zw - 2}
                      height={zh - 2}
                      fill="url(#int-fire-halo)"
                      opacity={0.4 + 0.25 * Math.sin(tick * 0.12 + z.id.charCodeAt(0))}
                    />
                  )}
                  <text
                    x={x + zw / 2}
                    y={y + zh / 2 - 4}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fill={room.status === 'unknown' ? '#4A4A6A' : 'rgba(90,130,180,0.65)'}
                    fontSize={10}
                    fontFamily="JetBrains Mono, monospace"
                    letterSpacing="0.04em"
                  >
                    {z.name}
                  </text>
                  <text
                    x={x + zw / 2}
                    y={y + zh / 2 + 9}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fill="rgba(60,100,140,0.35)"
                    fontSize={8}
                    fontFamily="JetBrains Mono, monospace"
                  >
                    {z.w * 4}m × {z.h * 3}m
                  </text>
                  <rect
                    x={x + 1}
                    y={y + 1}
                    width={zw - 2}
                    height={zh - 2}
                    fill="none"
                    stroke="rgba(30,60,100,0.5)"
                    strokeWidth={1}
                  />
                </g>
              )
            })}

            {animZones.map((z) => {
              const cx = PAD + z.cx * W
              const cy = PAD + z.cy * H
              const r1 = z.r * Math.min(W, H)
              const p = 1 + 0.07 * Math.sin(tick * 0.09 + z.id.charCodeAt(1))
              const color = room.status === 'critical' ? '#FF6B00' : '#F6C90E'
              return (
                <g key={z.id} filter="url(#int-glowY)">
                  <circle
                    cx={cx}
                    cy={cy}
                    r={r1 * 1.7 * p}
                    fill="none"
                    stroke={color}
                    strokeWidth={0.8}
                    opacity={0.18}
                  />
                  <circle
                    cx={cx}
                    cy={cy}
                    r={r1 * 1.2 * p}
                    fill={`${color}14`}
                    stroke={color}
                    strokeWidth={1}
                    opacity={0.35 + 0.2 * Math.sin(tick * 0.09)}
                  />
                  <circle
                    cx={cx}
                    cy={cy}
                    r={r1 * 0.65}
                    fill={`${color}2e`}
                    stroke={color}
                    strokeWidth={1.5}
                    opacity={0.9}
                  />
                  <circle cx={cx} cy={cy} r={4} fill={color} opacity={0.95} />
                  <g transform={`translate(${cx - 5},${cy - 20})`}>
                    <circle cx={5} cy={3} r={3.2} fill={color} opacity={0.9} />
                    <path
                      d="M1 13 Q1 7 5 7 Q9 7 9 13"
                      fill={color}
                      opacity={0.9}
                    />
                  </g>
                  <rect
                    x={cx + r1 * 0.65 + 3}
                    y={cy - 12}
                    width={44}
                    height={22}
                    rx={2}
                    fill="rgba(9,13,24,0.85)"
                    stroke={color}
                    strokeWidth={0.8}
                  />
                  <text
                    x={cx + r1 * 0.65 + 25}
                    y={cy - 2}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fill={color}
                    fontSize={10}
                    fontFamily="JetBrains Mono, monospace"
                    fontWeight={700}
                  >
                    {z.count}명
                  </text>
                  <text
                    x={cx + r1 * 0.65 + 25}
                    y={cy + 9}
                    textAnchor="middle"
                    dominantBaseline="middle"
                    fill={color}
                    fontSize={8}
                    fontFamily="JetBrains Mono, monospace"
                    opacity={0.7}
                  >
                    {Math.round(z.conf * 100)}%
                  </text>
                </g>
              )
            })}

            <g transform={`translate(${PAD + 8},${PAD + H - 28})`}>
              <text
                fill="rgba(60,100,140,0.5)"
                fontSize={8}
                fontFamily="JetBrains Mono, monospace"
              >
                ↑ N 1격자=4m
              </text>
            </g>
          </svg>

          <div className="flex flex-wrap justify-center gap-4">
            {[
              { color: '#F6C90E', label: '요구조자 추정 위치' },
              { color: '#FF4444', label: '화재/열 감지 구역' },
              { color: '#4A5568', label: '신호 없음' },
            ].map((l) => (
              <div key={l.label} className="flex items-center gap-1.5">
                <div
                  className="h-2 w-2 rounded-full opacity-80"
                  style={{ background: l.color }}
                />
                <span className="font-mono text-[9px] text-[#8A9AB8]">{l.label}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="flex-shrink-0 border-t border-[#1A2438] bg-[#0C1220] px-5 py-2.5">
        <div className="mb-2 text-[10px] font-bold uppercase tracking-[0.12em] text-[#8A9AB8]">
          내부 구역 현황
        </div>
        <div className="flex flex-wrap gap-1.5">
          {layout.zones.map((z) => (
            <div
              key={z.id}
              className="flex items-center gap-1.5 px-2.5 py-0.5"
              style={{
                background:
                  room.status === 'fire'
                    ? 'rgba(255,68,68,.1)'
                    : room.status === 'critical'
                      ? 'rgba(255,107,0,.1)'
                      : room.status === 'unknown'
                        ? 'rgba(60,60,90,.15)'
                        : 'rgba(20,40,64,0.4)',
                border: `1px solid ${s.color}40`,
              }}
            >
              <div
                className={`h-1 w-1 rounded-full ${room.status === 'fire' ? 'blink-dot' : ''}`}
                style={{ background: s.color }}
              />
              <span className="font-mono text-[10px] text-[#8A9AB8]">{z.name}</span>
              <span className="font-mono text-[9px] text-[#3A4558]">
                {z.w * 4}×{z.h * 3}m
              </span>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
