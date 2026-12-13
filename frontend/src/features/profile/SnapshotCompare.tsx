import { Select, type SelectOption } from '@/components/ui'
import { compareTitle } from './stats'
import type { SnapshotSummary } from './types'

export function SnapshotCompare({
  snapshots,
  value,
  onChange,
}: {
  snapshots: readonly SnapshotSummary[]
  value: number | null
  onChange: (id: number | null) => void
}) {
  const options: SelectOption[] = [
    { value: '', label: 'None' },
    ...snapshots.map((s) => ({
      value: String(s.id),
      label: compareTitle(s),
    })),
  ]
  return (
    <label className="flex items-center gap-2 text-xs text-muted max-sm:w-full">
      Compare with
      <Select
        className="w-full min-w-0 sm:w-56"
        aria-label="Compare with snapshot"
        options={options}
        value={value === null ? '' : String(value)}
        onChange={(e) => onChange(e.target.value === '' ? null : Number(e.target.value))}
      />
    </label>
  )
}
