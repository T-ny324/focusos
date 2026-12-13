import type { ButtonHTMLAttributes } from 'react'
import { Kbd } from './Kbd'

type Variant = 'primary' | 'ghost' | 'danger'

const styles: Record<Variant, string> = {
  primary:
    'bg-accent text-black hover:brightness-110 disabled:opacity-40 disabled:hover:brightness-100',
  ghost: 'border border-border text-fg hover:bg-panel-2 disabled:opacity-40',
  danger: 'border border-bad/50 text-bad hover:bg-bad/10 disabled:opacity-40',
}

export function Button({
  variant = 'ghost',
  hotkey,
  className = '',
  children,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; hotkey?: string }) {
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition pointer-coarse:min-h-11 ${styles[variant]} ${className}`}
      {...rest}
    >
      {children}
      {hotkey ? <Kbd>{hotkey}</Kbd> : null}
    </button>
  )
}
