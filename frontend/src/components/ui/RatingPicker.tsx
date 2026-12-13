import { useHotkey } from '@/lib/hotkeys'

/**
 * 1–5 picker. With `hotkeys`, digit keys 1–5 select (not while typing in an input).
 * `group` / `description` label those keys in the `?` overlay (e.g. group "Review", "Rate the day").
 */
export function RatingPicker({
  value,
  onChange,
  labels = ['1', '2', '3', '4', '5'],
  hotkeys = false,
  group = 'Rating',
  description = 'Rate',
  low,
  high,
}: {
  value: number | null
  onChange: (v: number) => void
  labels?: string[]
  hotkeys?: boolean
  group?: string
  description?: string
  low?: string
  high?: string
}) {
  useHotkey('1', () => onChange(1), `${description} 1`, { group, enabled: hotkeys })
  useHotkey('2', () => onChange(2), `${description} 2`, { group, enabled: hotkeys })
  useHotkey('3', () => onChange(3), `${description} 3`, { group, enabled: hotkeys })
  useHotkey('4', () => onChange(4), `${description} 4`, { group, enabled: hotkeys })
  useHotkey('5', () => onChange(5), `${description} 5`, { group, enabled: hotkeys })
  return (
    <div className="flex items-center gap-2">
      {low ? <span className="text-xs text-muted">{low}</span> : null}
      <div className="inline-flex overflow-hidden rounded-md border border-border">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            onClick={() => onChange(n)}
            className={`h-8 min-w-9 px-2.5 text-sm whitespace-nowrap transition pointer-coarse:h-11 pointer-coarse:min-w-11 ${
              value === n ? 'bg-accent text-black' : 'text-muted hover:bg-panel-2 hover:text-fg'
            }`}
            aria-pressed={value === n}
          >
            {labels[n - 1]}
          </button>
        ))}
      </div>
      {high ? <span className="text-xs text-muted">{high}</span> : null}
    </div>
  )
}
