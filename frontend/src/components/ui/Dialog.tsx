import type { ReactNode } from 'react'
import { HotkeyScope, useHotkey, useModalDepth } from '@/lib/hotkeys'
import { Kbd } from './Kbd'

/**
 * Modal dialog. Esc closes (even while typing); touch screens get a close button instead of the
 * esc hint. Keep dialogs keyboard-first: autoFocus the first field. Tall dialogs scroll.
 */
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
      className="fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-black/60 p-3 pt-[calc(0.75rem+env(safe-area-inset-top))] pb-[calc(0.75rem+env(safe-area-inset-bottom))] sm:p-8 sm:pt-[12vh]"
      onMouseDown={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        className={`w-full ${width} rounded-lg border border-border bg-panel p-4 shadow-xl sm:p-5`}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <header className="mb-4 flex items-center justify-between">
          <h2 className="text-sm font-semibold">{title}</h2>
          <Kbd>esc</Kbd>
          <button
            type="button"
            aria-label="Close"
            className="-mr-2 hidden h-11 w-11 items-center justify-center rounded-md text-muted hover:text-fg pointer-coarse:flex"
            onClick={onClose}
          >
            <svg viewBox="0 0 20 20" className="h-5 w-5" fill="none" stroke="currentColor">
              <path d="M5 5l10 10M15 5L5 15" strokeWidth="1.75" strokeLinecap="round" />
            </svg>
          </button>
        </header>
        <HotkeyScope.Provider value="modal">
          <div className="space-y-3">{children}</div>
          {footer ? (
            <footer className="mt-5 flex flex-wrap justify-end gap-2">{footer}</footer>
          ) : null}
        </HotkeyScope.Provider>
      </div>
    </div>
  )
}
