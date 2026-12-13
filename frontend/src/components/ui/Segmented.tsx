import { Kbd } from './Kbd'

export interface SegmentOption<T extends string> {
  value: T
  label: string
  /** Shown as a hint; the consumer registers the actual hotkey. */
  hotkey?: string
}

export function Segmented<T extends string>({
  options,
  value,
  onChange,
  className = '',
}: {
  options: SegmentOption<T>[]
  value: T | null
  onChange: (value: T) => void
  className?: string
}) {
  return (
    <div
      role="radiogroup"
      className={`inline-flex overflow-hidden rounded-md border border-border ${className}`}
    >
      {options.map((o) => {
        const active = o.value === value
        return (
          <button
            key={o.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(o.value)}
            className={`flex items-center gap-1.5 px-2.5 py-1 text-sm transition pointer-coarse:min-h-11 pointer-coarse:px-3 ${
              active ? 'bg-panel-2 text-fg' : 'text-muted hover:text-fg'
            }`}
          >
            {o.label}
            {o.hotkey ? <Kbd>{o.hotkey}</Kbd> : null}
          </button>
        )
      })}
    </div>
  )
}
