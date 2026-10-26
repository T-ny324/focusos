import { createContext, useCallback, useMemo, useState, type ReactNode } from 'react'
import { ApiError } from '@/lib/api'

type Kind = 'info' | 'ok' | 'error'
interface Toast {
  id: number
  kind: Kind
  message: string
}
export interface ToastApi {
  toast: (message: string, kind?: Kind) => void
  toastError: (err: unknown, fallback?: string) => void
}

export const ToastContext = createContext<ToastApi | null>(null)
let nextId = 1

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
            : `${fallback} (${err.status})`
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
