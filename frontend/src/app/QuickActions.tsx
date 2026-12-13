import { useState } from 'react'
import { useCurrentSession } from '@/features/focus'
import { registry } from '@/lib/hotkeys'

/**
 * Touch-screen stand-in for the global hotkeys (q, s, k, d): a floating button that fires the same
 * handlers through `registry.trigger`, so the dialogs and toasts are exactly the keyboard ones.
 * Only shown on devices with a touch screen (`any-pointer: coarse`).
 */
const ACTIONS = [
  { combo: 'd', group: 'Focus', label: 'Log distraction', needsSession: true },
  { combo: 'q', group: 'Practice', label: 'Log question', needsSession: false },
  { combo: 's', group: 'Planner', label: 'Start next block', needsSession: false },
  { combo: 'k', group: 'Planner', label: 'Skip next block', needsSession: false },
] as const

export function QuickActions() {
  const [open, setOpen] = useState(false)
  const session = useCurrentSession()
  const running = Boolean(session.data)
  const actions = ACTIONS.filter((a) => !a.needsSession || running)

  return (
    <div className="hidden any-pointer-coarse:block">
      {open ? <div className="fixed inset-0 z-30" onClick={() => setOpen(false)} /> : null}
      <div className="fixed right-[calc(1rem+env(safe-area-inset-right))] bottom-[calc(1rem+env(safe-area-inset-bottom))] z-30 flex flex-col items-end gap-2">
        {open
          ? actions.map((a) => (
              <button
                key={a.combo}
                type="button"
                className="min-h-11 rounded-full border border-border bg-panel px-4 text-sm font-medium text-fg shadow-lg"
                onClick={() => {
                  setOpen(false)
                  registry.trigger(a.combo, a.group)
                }}
              >
                {a.label}
              </button>
            ))
          : null}
        <button
          type="button"
          aria-label={open ? 'Close quick actions' : 'Quick actions'}
          aria-expanded={open}
          className="flex h-14 w-14 items-center justify-center rounded-full bg-accent text-black shadow-lg"
          onClick={() => setOpen((o) => !o)}
        >
          <svg
            viewBox="0 0 20 20"
            className={`h-6 w-6 transition-transform ${open ? 'rotate-45' : ''}`}
            fill="none"
            stroke="currentColor"
          >
            <path d="M10 4v12M4 10h12" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </button>
      </div>
    </div>
  )
}
