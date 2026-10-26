import { createContext } from 'react'

export type ToastKind = 'info' | 'ok' | 'error'

export interface ToastApi {
  toast: (message: string, kind?: ToastKind) => void
  toastError: (err: unknown, fallback?: string) => void
}

export const ToastContext = createContext<ToastApi | null>(null)
