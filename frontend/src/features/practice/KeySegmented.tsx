import type { KeyboardEvent } from 'react'
import { Segmented, type SegmentOption } from '@/components/ui'

/**
 * Segmented control that can be driven from the keyboard once a segment has focus:
 * ←/→ (or ↑/↓) step the selection; with `digits`, the keys 1–9 pick the nth option.
 */
export function KeySegmented<T extends string>({
  options,
  value,
  onChange,
  digits = false,
  className,
}: {
  options: SegmentOption<T>[]
  value: T | null
  onChange: (value: T) => void
  digits?: boolean
  className?: string
}) {
  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    const idx = options.findIndex((o) => o.value === value)
    let next: SegmentOption<T> | undefined
    if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
      next = options[Math.min(options.length - 1, idx + 1)]
    } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
      next = options[Math.max(0, idx - 1)]
    } else if (digits && /^[1-9]$/.test(e.key)) {
      next = options[Number(e.key) - 1]
    }
    if (!next) return
    e.preventDefault()
    if (next.value !== value) onChange(next.value)
  }
  return (
    <div className="inline-flex max-w-full" onKeyDown={onKeyDown}>
      <Segmented
        options={options}
        value={value}
        onChange={onChange}
        className={`pointer-coarse:[&_button]:min-h-11 pointer-coarse:[&_button]:px-3 ${className ?? ''}`}
      />
    </div>
  )
}
