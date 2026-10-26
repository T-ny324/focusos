import type { InputHTMLAttributes, ReactNode } from 'react'

export const inputClass =
  'w-full rounded-md border border-border bg-panel-2 px-2.5 py-1.5 text-sm text-fg placeholder:text-muted/70 outline-none focus:border-accent disabled:opacity-50'

export function Field({
  label,
  hint,
  error,
  children,
  className = '',
}: {
  label?: ReactNode
  hint?: ReactNode
  error?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <label className={`block ${className}`}>
      {label ? <span className="mb-1 block text-xs font-medium text-muted">{label}</span> : null}
      {children}
      {error ? (
        <span className="mt-1 block text-xs text-bad">{error}</span>
      ) : hint ? (
        <span className="mt-1 block text-xs text-muted">{hint}</span>
      ) : null}
    </label>
  )
}

export function Input({ className = '', ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={`${inputClass} ${className}`} {...rest} />
}
