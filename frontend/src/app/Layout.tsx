import { useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { SessionBanner } from '@/features/focus'
import { applyTheme, usePrefs } from '@/features/settings'
import { api } from '@/lib/api'
import { Button, Dialog } from '@/components/ui'
import { installGlobalHotkeys, registry, useHotkey } from '@/lib/hotkeys'
import { useIsPhone } from '@/lib/media'
import { GlobalActions } from './GlobalActions'
import { HelpOverlay } from './HelpOverlay'
import { NAV } from './nav'
import { QuickActions } from './QuickActions'
import { TabBar } from './TabBar'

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

function NavLinks({
  implemented,
  onNavigate,
}: {
  implemented: Set<string>
  onNavigate?: () => void
}) {
  return (
    <nav className="flex-1 overflow-y-auto px-2">
      {NAV.map((item) => {
        const ready = item.milestone === 'M0' || implemented.has(item.module)
        return (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === '/'}
            onClick={onNavigate}
            className={({ isActive }) =>
              `flex items-center justify-between rounded-md px-2 py-1.5 text-sm pointer-coarse:py-2.5 pointer-coarse:text-base ${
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
  )
}

export function Layout() {
  useEffect(() => installGlobalHotkeys(), [])
  const prefs = usePrefs()
  const theme = prefs.data?.theme
  useEffect(() => {
    if (!theme) return
    applyTheme(theme)
    // Browser chrome / installed-app status bar follow the theme's background.
    const bg = getComputedStyle(document.documentElement).getPropertyValue('--color-bg').trim()
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', bg)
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
  const location = useLocation()
  const phone = useIsPhone()
  // The phone's More sheet belongs to the history entry it was opened on: any navigation (a link,
  // the back gesture) closes it. Widening past phone width closes it too, so a hidden sheet never
  // keeps the page hotkeys suppressed.
  const [moreOpenAt, setMoreOpenAt] = useState<string | null>(null)
  // Leaving phone width forgets the sheet, so rotating back never reopens it.
  if (!phone && moreOpenAt !== null) setMoreOpenAt(null)
  const moreOpen = moreOpenAt === location.key && phone
  const closeMore = () => setMoreOpenAt(null)
  const logQuestion = () => {
    closeMore()
    // Open the global quick-log dialog once the sheet has closed and popped its modal depth
    // (trigger refuses global bindings while a modal is open); retry briefly rather than rely on
    // exact effect timing.
    let tries = 0
    const fire = () => {
      if (!registry.trigger('q', 'Practice') && ++tries < 10) setTimeout(fire, 30)
    }
    setTimeout(fire, 0)
  }
  const current = NAV.find((item) =>
    item.path === '/' ? location.pathname === '/' : location.pathname.startsWith(item.path),
  )
  const dayKey = health.data ? health.data.day_key : health.isError ? 'server offline' : '…'

  const brand = (
    <div className="px-4 py-4">
      <div className="text-sm font-semibold tracking-tight">FocusOS</div>
      <div className="text-xs text-muted">{dayKey}</div>
    </div>
  )
  const footer = (
    <div className="border-t border-border px-4 py-3 text-xs text-muted">
      <div>
        v{health.data?.version ?? '?'} · llm: {health.data?.llm_provider ?? '?'}
      </div>
      <button
        type="button"
        className="mt-1 hover:text-fg pointer-coarse:hidden"
        onClick={() => registry.trigger('?', 'Shell')}
      >
        <kbd>?</kbd> shortcuts
      </button>
    </div>
  )

  return (
    <div className="flex h-full pt-[env(safe-area-inset-top)] pr-[env(safe-area-inset-right)] pl-[env(safe-area-inset-left)]">
      {/* Behind the iOS status bar when installed to the home screen (black-translucent). */}
      <div className="fixed inset-x-0 top-0 z-50 h-[env(safe-area-inset-top)] bg-bg" />
      <aside className="hidden w-48 shrink-0 flex-col border-r border-border bg-panel md:flex">
        {brand}
        <NavLinks implemented={implemented} />
        {footer}
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        {phone ? (
          <header className="flex min-h-12 items-center gap-3 border-b border-border bg-panel px-4">
            <div className="min-w-0 flex-1 truncate text-base font-semibold">
              {current?.label ?? 'FocusOS'}
            </div>
            {/* Today's screen shows the date itself. */}
            {location.pathname === '/today' ? null : (
              <div className="text-xs text-muted">{dayKey}</div>
            )}
          </header>
        ) : null}
        <main className="flex-1 overflow-y-auto">
          <div
            className={`mx-auto max-w-5xl ${
              phone
                ? 'px-3 pt-4 pb-[calc(5.5rem+env(safe-area-inset-bottom))]'
                : 'px-6 py-6 any-pointer-coarse:pb-[calc(6rem+env(safe-area-inset-bottom))]'
            }`}
          >
            {/* The phone's Today screen shows the running session itself. */}
            {phone && location.pathname === '/today' ? null : <SessionBanner />}
            <Outlet />
          </div>
        </main>
      </div>
      {phone ? (
        <>
          <TabBar onMore={() => setMoreOpenAt(location.key)} moreOpen={moreOpen} />
          <Dialog open={moreOpen} onClose={closeMore} title="More">
            <Button variant="primary" className="w-full" onClick={logQuestion}>
              Log a question
            </Button>
            <NavLinks implemented={implemented} onNavigate={closeMore} />
            {footer}
          </Dialog>
        </>
      ) : (
        <QuickActions />
      )}
      <NavShortcuts />
      <GlobalActions />
      <HelpOverlay />
    </div>
  )
}
