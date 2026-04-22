import type { RoomStatus } from '../types'

type StatusToken = {
  fill: string
  stroke: string
  label: string
  color: string
  bg: string
}

export const STATUS: Record<RoomStatus, StatusToken> = {
  critical: {
    fill: 'rgba(255,107,0,.18)',
    stroke: '#FF6B00',
    label: 'CRITICAL',
    color: '#FF6B00',
    bg: 'rgba(255,107,0,.12)',
  },
  person: {
    fill: 'rgba(246,201,14,.14)',
    stroke: '#F6C90E',
    label: 'DETECTED',
    color: '#F6C90E',
    bg: 'rgba(246,201,14,.1)',
  },
  fire: {
    fill: 'rgba(255,68,68,.18)',
    stroke: '#FF4444',
    label: 'NO ENTRY',
    color: '#FF4444',
    bg: 'rgba(255,68,68,.12)',
  },
  clear: {
    fill: 'rgba(77,208,160,.04)',
    stroke: '#1A3040',
    label: 'CLEAR',
    color: '#4DD0A0',
    bg: 'rgba(77,208,160,.08)',
  },
  unknown: {
    fill: 'rgba(60,60,90,.18)',
    stroke: '#2A2A4A',
    label: 'NO SIGNAL',
    color: '#4A5568',
    bg: 'rgba(60,60,90,.1)',
  },
}

export const PRIORITY_ORDER: Record<RoomStatus, number> = {
  critical: 0,
  fire: 1,
  person: 2,
  unknown: 3,
  clear: 4,
}
