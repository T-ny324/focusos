import { useQuery } from '@tanstack/react-query'
import { type ReactNode, useEffect, useState, useSyncExternalStore } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { SessionBanner } from '@/features/focus'
import { applyTheme, usePrefs } from '@/features/settings'
import { api } from '@/lib/api'
import { installGlobalHotkeys, registry, useHotkey, useModalDepth } from '@/lib/hotkeys'
import { GlobalActions } from './GlobalActions'
import { HelpOverlay } from './HelpOverlay'
import { NAV } from './nav'
import { QuickActions } from './QuickActions'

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

const WIDE = '(min-width: 768px)' // Tailwind md: the sidebar is visible from here up

function subscribeWide(onChange: () => void): () => void {
  const mq = window.matchMedia(WIDE)
  mq.addEventListener('change', onChange)
  return () => mq.removeEventListener('change', onChange)
}

/** True while the sidebar is showing (md and up), so the phone drawer cannot be open. */
function useWide(): boolean {
  return useSyncExternalStore(subscribeWide, () => window.matchMedia(WIDE).matches)
}

/** Phone navigation: a slide-in copy of the sidebar. Counts as a modal so page keys stay quiet. */
function NavDrawer({
  open,
  onClose,
  children,
}: {
  open: boolean
  onClose: () => void
  children: ReactNode
}) {
  useModalDepth(open)
  useHotkey('esc', onClose, 'Close menu', { group: 'Shell', scope: 'modal', enabled: open })
  if (!open) return null
  return (
    <div className="fixed inset-0 z-40 md:hidden">
      <div className="absolute inset-0 bg-black/60" onClick={onClose} />
      <aside className="absolute inset-y-0 left-0 flex w-64 max-w-[80vw] flex-col border-r border-border bg-panel pt-[env(safe-area-inset-top)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]">
        {children}
      </aside>
    </div>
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
  // The drawer belongs to the history entry it was opened on: any navigation (a link, the back
  // gesture) closes it. Rotating to a width with the sidebar closes it too, so a hidden drawer
  // never keeps the page hotkeys suppressed.
  const [menuOpenAt, setMenuOpenAt] = useState<string | null>(null)
  const wide = useWide()
  const menuOpen = menuOpenAt === location.key && !wide
  const closeMenu = () => setMenuOpenAt(null)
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
      <NavDrawer open={menuOpen} onClose={closeMenu}>
        {brand}
        <NavLinks implemented={implemented} onNavigate={closeMenu} />
        {footer}
      </NavDrawer>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-3 border-b border-border bg-panel px-2 py-1.5 md:hidden">
          <button
            type="button"
            aria-label="Open menu"
            className="flex h-11 w-11 items-center justify-center rounded-md text-fg hover:bg-panel-2"
            onClick={() => setMenuOpenAt(location.key)}
          >
            <svg viewBox="0 0 20 20" className="h-5 w-5" fill="none" stroke="currentColor">
              <path d="M3 5h14M3 10h14M3 15h14" strokeWidth="1.75" strokeLinecap="round" />
            </svg>
          </button>
          <div className="min-w-0 flex-1 truncate text-sm font-semibold">
            {current?.label ?? 'FocusOS'}
          </div>
          <div className="pr-2 text-xs text-muted">{dayKey}</div>
        </header>
        <main className="flex-1 overflow-y-auto">
          <div className="mx-auto max-w-5xl px-3 py-4 pb-[calc(1.5rem+env(safe-area-inset-bottom))] sm:px-6 sm:py-6 any-pointer-coarse:pb-[calc(6rem+env(safe-area-inset-bottom))]">
            <SessionBanner />
            <Outlet />
          </div>
        </main>
      </div>
      <NavShortcuts />
      <GlobalActions />
      <QuickActions />
      <HelpOverlay />
    </div>
  )
}
