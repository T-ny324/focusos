import type { ReactNode } from 'react'
import { HotkeyScope, useHotkey, useModalDepth } from '@/lib/hotkeys'
import { Kbd } from './Kbd'

/** Modal dialog. Esc closes (even while typing). Keep dialogs keyboard-first: autoFocus the first field. */
export function Dialog({
  open,
  onClose,
  title,
  children,
  footer,
  width = 'max-w-lg',
}: {
  open: boolean
  onClose: () => void
  title: ReactNode
  children: ReactNode
  footer?: ReactNode
  width?: string
}) {
  useModalDepth(open)
  useHotkey('esc', onClose, 'Close dialog', {
    group: 'Dialog',
    whileTyping: true,
    enabled: open,
    scope: 'modal',
  })
  if (!open) return null
  return (
    <div
      className="fixed inset-0 z-40 flex items-start justify-center bg-black/60 p-8 pt-[12vh]"
      onMouseDown={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        className={`w-full ${width} rounded-lg border border-border bg-panel p-5 shadow-xl`}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <header className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-semibold">{title}</h2>
          <Kbd>esc</Kbd>
        </header>
        <HotkeyScope.Provider value="modal">
          <div className="space-y-3">{children}</div>
          {footer ? <footer className="mt-5 flex justify-end gap-2">{footer}</footer> : null}
        </HotkeyScope.Provider>
      </div>
    </div>
  )
}
