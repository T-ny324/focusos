import type { ReactNode } from 'react'
import { HotkeyScope, useHotkey, useModalDepth } from '@/lib/hotkeys'
import { useIsPhone, useVisibleArea } from '@/lib/media'
import { Kbd } from './Kbd'

/**
 * Modal dialog. Esc closes (even while typing); touch screens get a close button instead of the
 * esc hint. Keep dialogs keyboard-first: autoFocus the first field. Tall dialogs scroll.
 * On a phone it is a bottom sheet sized to the visible area, so the on-screen keyboard never covers
 * it, with the footer (the main action) pinned to its bottom edge within thumb reach.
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
  const phone = useIsPhone()
  const area = useVisibleArea(open && phone)
  if (!open) return null
  const backdrop = phone
    ? 'fixed inset-x-0 top-0 bottom-0 z-40 flex flex-col justify-end bg-black/60 pt-[calc(1rem+env(safe-area-inset-top))]'
    : 'fixed inset-0 z-40 flex items-start justify-center overflow-y-auto bg-black/60 p-8 pt-[12vh]'
  const panel = phone
    ? 'flex max-h-full w-full flex-col overflow-y-auto overscroll-contain rounded-t-2xl border-t border-border bg-panel px-4 pt-2 shadow-xl'
    : `w-full ${width} rounded-lg border border-border bg-panel p-5 shadow-xl`
  return (
    <div
      className={backdrop}
      style={area ? { top: area.top, height: area.height, bottom: 'auto' } : undefined}
      onMouseDown={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        className={panel}
        onMouseDown={(e) => e.stopPropagation()}
      >
        {phone ? <div className="mx-auto mb-1 h-1 w-10 shrink-0 rounded-full bg-border" /> : null}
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
            <footer
              className={
                phone
                  ? 'sticky bottom-0 mt-4 flex flex-wrap justify-end gap-2 border-t border-border bg-panel pt-3 pb-[calc(0.75rem+env(safe-area-inset-bottom))]'
                  : 'mt-5 flex flex-wrap justify-end gap-2'
              }
            >
              {footer}
            </footer>
          ) : phone ? (
            <div className="shrink-0 pb-[calc(1rem+env(safe-area-inset-bottom))]" />
          ) : null}
        </HotkeyScope.Provider>
      </div>
    </div>
  )
}
