import type { ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import { useCurrentSession } from '@/features/focus'

/**
 * Phone navigation (below md): the profile, the three pages used on the phone, and More, within thumb reach.
 * Rendered only by the phone layout; the iPad and the Mac keep the sidebar.
 */
export function TabBar({ onMore, moreOpen }: { onMore: () => void; moreOpen: boolean }) {
  const session = useCurrentSession()
  const running = Boolean(session.data)
  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-30 flex border-t border-border bg-panel pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)]"
    >
      <Tab to="/" label="Profile" icon={ICONS.profile} />
      <Tab to="/today" label="Today" icon={ICONS.today} />
      <Tab to="/focus" label="Focus" icon={ICONS.focus} dot={running} />
      <Tab to="/habits" label="Habits" icon={ICONS.habits} />
      <button
        type="button"
        aria-expanded={moreOpen}
        onClick={onMore}
        className={`flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] ${
          moreOpen ? 'text-accent' : 'text-muted'
        }`}
      >
        {ICONS.more}
        More
      </button>
    </nav>
  )
}

function Tab({
  to,
  label,
  icon,
  dot,
}: {
  to: string
  label: string
  icon: ReactNode
  dot?: boolean
}) {
  return (
    <NavLink
      to={to}
      end={to === '/'}
      className={({ isActive }) =>
        `relative flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-[11px] ${
          isActive ? 'text-accent' : 'text-muted'
        }`
      }
    >
      {icon}
      {label}
      {dot ? (
        <span
          aria-label="session running"
          className="absolute top-2 left-[calc(50%+0.6rem)] h-2 w-2 rounded-full bg-ok"
        />
      ) : null}
    </NavLink>
  )
}

const svg = (d: ReactNode) => (
  <svg
    viewBox="0 0 24 24"
    className="h-6 w-6"
    fill="none"
    stroke="currentColor"
    strokeWidth="1.75"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    {d}
  </svg>
)

const ICONS = {
  profile: svg(
    <>
      <path d="M12 3l8 5.5-3 9.5H7L4 8.5z" />
      <path d="M12 8l4 3-1.5 4.5h-5L8 11z" />
    </>,
  ),
  today: svg(
    <>
      <rect x="4" y="5" width="16" height="15" rx="2" />
      <path d="M4 10h16M9 3v4M15 3v4" />
    </>,
  ),
  focus: svg(
    <>
      <circle cx="12" cy="13" r="7" />
      <path d="M12 13V9.5M10 3h4" />
    </>,
  ),
  habits: svg(
    <>
      <rect x="4" y="4" width="16" height="16" rx="3" />
      <path d="M8.5 12.5l2.5 2.5 4.5-5" />
    </>,
  ),
  more: svg(
    <>
      <circle cx="6" cy="12" r="1" />
      <circle cx="12" cy="12" r="1" />
      <circle cx="18" cy="12" r="1" />
    </>,
  ),
}
