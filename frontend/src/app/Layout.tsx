import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { SessionBanner } from '@/features/focus'
import { applyTheme, usePrefs } from '@/features/settings'
import { api } from '@/lib/api'
import { installGlobalHotkeys, useHotkey } from '@/lib/hotkeys'
import { GlobalActions } from './GlobalActions'
import { HelpOverlay } from './HelpOverlay'
import { NAV } from './nav'

interface Health {
  ok: boolean
  version: string
  day_key: string
  env: string
  llm_provider: string
}
interface ModuleInfo {
  name: string
  milestone: string
  implemented: boolean
}

function NavShortcuts() {
  const navigate = useNavigate()
  // One hook per item (NAV is static, so hook order is stable).
  for (const item of NAV) {
    // eslint-disable-next-line react-hooks/rules-of-hooks
    useHotkey(`g ${item.key}`, () => navigate(item.path), `Go to ${item.label}`, {
      group: 'Navigation',
    })
  }
  return null
}

export function Layout() {
  useEffect(() => installGlobalHotkeys(), [])
  const prefs = usePrefs()
  const theme = prefs.data?.theme
  useEffect(() => {
    if (theme) applyTheme(theme)
  }, [theme])
  const health = useQuery({
    queryKey: ['health'],
    queryFn: () => api.get<Health>('/health'),
    refetchInterval: 30_000,
  })
  const modules = useQuery({
    queryKey: ['modules'],
    queryFn: () => api.get<ModuleInfo[]>('/modules'),
    staleTime: Infinity,
  })
  const implemented = new Set(modules.data?.filter((m) => m.implemented).map((m) => m.name))

  return (
    <div className="flex h-full">
      <aside className="flex w-48 shrink-0 flex-col border-r border-border bg-panel">
        <div className="px-4 py-4">
          <div className="text-sm font-semibold tracking-tight">FocusOS</div>
          <div className="text-xs text-muted">
            {health.data ? health.data.day_key : health.isError ? 'server offline' : '…'}
          </div>
        </div>
        <nav className="flex-1 px-2">
          {NAV.map((item) => {
            const ready = item.milestone === 'M0' || implemented.has(item.module)
            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === '/'}
                className={({ isActive }) =>
                  `flex items-center justify-between rounded-md px-2 py-1.5 text-sm ${
                    isActive ? 'bg-panel-2 text-fg' : 'text-muted hover:text-fg'
                  }`
                }
              >
                <span>{item.label}</span>
                {ready ? (
                  <kbd>g {item.key}</kbd>
                ) : (
                  <span className="text-[10px]">{item.milestone}</span>
                )}
              </NavLink>
            )
          })}
        </nav>
        <div className="border-t border-border px-4 py-3 text-xs text-muted">
          <div>
            v{health.data?.version ?? '?'} · llm: {health.data?.llm_provider ?? '?'}
          </div>
          <div className="mt-1">
            <kbd>?</kbd> shortcuts
          </div>
        </div>
      </aside>
      <main className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-5xl px-6 py-6">
          <SessionBanner />
          <Outlet />
        </div>
      </main>
      <NavShortcuts />
      <GlobalActions />
      <HelpOverlay />
    </div>
  )
}
