import { useHotkey } from '@/lib/hotkeys'

/** 1–5 picker. With `hotkeys`, digit keys 1–5 select (not while typing in an input). */
export function RatingPicker({
  value,
  onChange,
  labels = ['1', '2', '3', '4', '5'],
  hotkeys = false,
  low,
  high,
}: {
  value: number | null
  onChange: (v: number) => void
  labels?: string[]
  hotkeys?: boolean
  low?: string
  high?: string
}) {
  useHotkey('1', () => onChange(1), 'Rate 1', { group: 'Rating', enabled: hotkeys })
  useHotkey('2', () => onChange(2), 'Rate 2', { group: 'Rating', enabled: hotkeys })
  useHotkey('3', () => onChange(3), 'Rate 3', { group: 'Rating', enabled: hotkeys })
  useHotkey('4', () => onChange(4), 'Rate 4', { group: 'Rating', enabled: hotkeys })
  useHotkey('5', () => onChange(5), 'Rate 5', { group: 'Rating', enabled: hotkeys })
  return (
    <div className="flex items-center gap-2">
      {low ? <span className="text-xs text-muted">{low}</span> : null}
      <div className="inline-flex overflow-hidden rounded-md border border-border">
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            onClick={() => onChange(n)}
            className={`h-8 w-9 text-sm transition ${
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
