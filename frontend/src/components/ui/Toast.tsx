import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { ApiError } from '@/lib/api'
import { ToastContext, type ToastKind } from './toastContext'

type Kind = ToastKind
interface Toast {
  id: number
  kind: Kind
  message: string
}
let nextId = 1

/** Structured API errors (`{error, message, …}`, e.g. a 409 revision_mismatch) carry a message. */
function detailMessage(detail: unknown): string | null {
  if (detail && typeof detail === 'object' && 'message' in detail) {
    const m = (detail as { message: unknown }).message
    return typeof m === 'string' ? m : null
  }
  return null
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const toast = useCallback((message: string, kind: Kind = 'info') => {
    const id = nextId++
    setItems((xs) => [...xs, { id, kind, message }])
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), 4000)
  }, [])
  const toastError = useCallback(
    (err: unknown, fallback = 'Something went wrong') => {
      const message =
        err instanceof ApiError
          ? typeof err.detail === 'string'
            ? err.detail
            : (detailMessage(err.detail) ?? `${fallback} (${err.status})`)
          : err instanceof Error
            ? err.message
            : fallback
      toast(message, 'error')
    },
    [toast],
  )
  const api = useMemo(() => ({ toast, toastError }), [toast, toastError])
  const colors: Record<Kind, string> = {
    info: 'border-border',
    ok: 'border-ok/60',
    error: 'border-bad/60',
  }
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="pointer-events-none fixed right-4 bottom-4 z-50 flex w-80 flex-col gap-2">
        {items.map((t) => (
          <div
            key={t.id}
            className={`pointer-events-auto rounded-md border bg-panel px-3 py-2 text-sm shadow-lg ${colors[t.kind]}`}
          >
            {t.message}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}
