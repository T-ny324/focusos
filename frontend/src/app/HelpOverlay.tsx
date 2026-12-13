import { useState } from 'react'
import { Kbd } from '@/components/ui/Kbd'
import { registry, useHotkey, useModalDepth } from '@/lib/hotkeys'

export function HelpOverlay() {
  const [open, setOpen] = useState(false)
  useModalDepth(open)
  // `?` stays available inside dialogs (modal scope) so the overlay can list their keys.
  useHotkey('?', () => setOpen((o) => !o), 'Show keyboard shortcuts', {
    group: 'Shell',
    scope: 'modal',
  })
  useHotkey('esc', () => setOpen(false), 'Close overlay', {
    group: 'Shell',
    whileTyping: true,
    scope: 'modal',
    enabled: open,
  })
  if (!open) return null
  const groups = new Map<string, ReturnType<typeof registry.list>>()
  for (const b of registry.list()) {
    const g = b.group ?? 'Page'
    groups.set(g, [...(groups.get(g) ?? []), b])
  }
  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/60 p-3 sm:p-8"
      onClick={() => setOpen(false)}
    >
      <div
        className="w-full max-w-2xl rounded-lg border border-border bg-panel p-5 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-semibold">Keyboard shortcuts</h2>
          <Kbd>esc</Kbd>
        </div>
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
          {[...groups.entries()].map(([group, items]) => (
            <div key={group}>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">
                {group}
              </h3>
              <ul className="space-y-1.5">
                {items.map((b, i) => (
                  <li key={i} className="flex items-center justify-between text-sm">
                    <span>{b.description}</span>
                    <Kbd>{b.combo}</Kbd>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
