import { useRef, type KeyboardEvent } from 'react'
import { inputClass } from '@/components/ui'
import type { Top3Slots } from './ritual'

/**
 * Three single-line inputs. Enter moves to the next slot; on the third slot it calls `onLastEnter`
 * when given, otherwise the surrounding form submits natively.
 */
export function TopThreeInputs({
  values,
  onChange,
  autoFocus = false,
  placeholders,
  onLastEnter,
  disabled = false,
}: {
  values: Top3Slots
  onChange: (next: Top3Slots) => void
  /** Focus the first slot on mount. */
  autoFocus?: boolean
  placeholders?: Top3Slots
  /** Enter in the third slot: omit to let the form submit. */
  onLastEnter?: () => void
  disabled?: boolean
}) {
  const refs = useRef<(HTMLInputElement | null)[]>([])

  const handleKey = (i: number) => (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== 'Enter' || e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return
    if (i < 2) {
      e.preventDefault()
      refs.current[i + 1]?.focus()
    } else if (onLastEnter) {
      e.preventDefault()
      onLastEnter()
    }
  }

  const setSlot = (i: number, value: string) => {
    const next: Top3Slots = [values[0], values[1], values[2]]
    next[i] = value
    onChange(next)
  }

  return (
    <ol className="space-y-1.5">
      {[0, 1, 2].map((i) => (
        <li key={i} className="flex items-center gap-2">
          <span className="w-3 text-right text-xs tabular-nums text-muted">{i + 1}</span>
          <input
            ref={(el) => {
              refs.current[i] = el
            }}
            className={inputClass}
            value={values[i]}
            onChange={(e) => setSlot(i, e.target.value)}
            onKeyDown={handleKey(i)}
            autoFocus={autoFocus && i === 0}
            placeholder={placeholders?.[i]}
            disabled={disabled}
            maxLength={200}
            autoComplete="off"
            spellCheck={false}
          />
        </li>
      ))}
    </ol>
  )
}
