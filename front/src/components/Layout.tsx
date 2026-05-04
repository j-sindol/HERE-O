import { Outlet, Link, useLocation } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { useUiStore } from '@/stores/uiStore'
import { env } from '@/lib/env'

function useNow() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(id)
  }, [])
  return now
}

export function Layout() {
  const now = useNow()
  const location = useLocation()
  const isMain = location.pathname === '/'
  const wsConnected = useUiStore((s) => s.wsConnected)
  const showDisconnected = !env.useMock && !wsConnected

  return (
    <div className="flex min-h-svh flex-col bg-surface-base">
      <header className="flex h-[52px] flex-shrink-0 items-center gap-4 border-b border-border-subtle bg-surface-panel px-5">
        <Link to="/" className="flex items-center gap-2">
          <span className="text-[15px] font-bold tracking-tight text-text-primary">HERE:O</span>
        </Link>

        {!isMain && (
          <Link
            to="/"
            className="rounded border border-border-strong bg-surface-base px-2 py-1 text-[11px] font-semibold text-action-secondary transition hover:bg-surface-raised"
          >
            ◀ 관리자 메인
          </Link>
        )}

        <Link
          to="/buildings"
          className={`rounded border px-2 py-1 text-[11px] font-semibold transition hover:bg-surface-raised ${
            location.pathname.startsWith('/buildings')
              ? 'border-action-primary bg-surface-raised text-action-primary'
              : 'border-border-default bg-surface-base text-text-secondary'
          }`}
        >
          건물 관리
        </Link>

        <Link
          to="/incidents"
          className={`rounded border px-2 py-1 text-[11px] font-semibold transition hover:bg-surface-raised ${
            location.pathname.startsWith('/incidents')
              ? 'border-action-primary bg-surface-raised text-action-primary'
              : 'border-border-default bg-surface-base text-text-secondary'
          }`}
        >
          이벤트 이력
        </Link>

        <div className="flex-1" />

        {showDisconnected && (
          <span className="flex items-center gap-1.5 rounded border border-status-fire/50 bg-surface-raised px-2.5 py-1 text-[11px] font-semibold text-status-fire">
            <span>●</span>
            실시간 연결 끊김
          </span>
        )}

        <div className="flex flex-col items-end">
          <span className="tabular-nums text-[13px] font-semibold text-text-primary">
            {now.toTimeString().slice(0, 8)}
          </span>
          <span className="flex items-center gap-1 text-[10px] font-semibold text-status-clear">
            <span className="blink-dot">●</span>
            LIVE
          </span>
        </div>
      </header>

      <main className="flex flex-1 flex-col">
        <Outlet />
      </main>
    </div>
  )
}
