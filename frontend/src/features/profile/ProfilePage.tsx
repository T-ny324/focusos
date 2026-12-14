import { useMemo, useState } from 'react'
import { Button, Card, Kbd } from '@/components/ui'
import { ProgressCard } from '@/features/tutor'
import { useHotkey } from '@/lib/hotkeys'
import { useIsPhone } from '@/lib/media'
import { todayKey } from '@/lib/time'
import { useSnapshot, useSnapshots, useStatsCurrent } from './api'
import { AttributeHistory } from './AttributeHistory'
import { SaveSnapshotDialog } from './SaveSnapshotDialog'
import { SnapshotCompare } from './SnapshotCompare'
import { StatsRadar } from './StatsRadar'
import { StatsTable } from './StatsTable'
import { compareTitle, formatScore, mergeRows, pickDefaultCompare, rankFallback } from './stats'
import type { SkillRadarAxis } from './types'

export function ProfilePage() {
  const [saveOpen, setSaveOpen] = useState(false)
  const phone = useIsPhone()
  useHotkey('n', () => setSaveOpen(true), 'Save stats snapshot', { group: 'Profile' })

  return (
    <div className="space-y-4">
      {/* The phone's top bar already names the page. */}
      <header className={phone ? 'hidden' : 'flex items-baseline justify-between'}>
        <h1 className="text-lg font-semibold tracking-tight">Profile</h1>
        <p className="text-xs text-muted pointer-coarse:hidden">
          <Kbd>n</Kbd> save a stats snapshot
        </p>
      </header>
      {/* Stats first; the phone shows only the stats, the per-track progress bars stay on bigger screens. */}
      <StatsCard onSave={() => setSaveOpen(true)} />
      {phone ? null : <ProgressCard />}
      <p className="text-xs text-muted">
        The rest of the profile (focus heatmap, estimation accuracy, skip triggers) is M3 and not
        built yet.
      </p>
      <SaveSnapshotDialog open={saveOpen} onClose={() => setSaveOpen(false)} />
    </div>
  )
}

function Chips({
  title,
  keys,
  axes,
}: {
  title: string
  keys: readonly string[]
  axes: readonly SkillRadarAxis[]
}) {
  const byKey = new Map(axes.map((a) => [a.attribute_key, a]))
  const items = keys.flatMap((k) => {
    const a = byKey.get(k)
    return a ? [a] : []
  })
  if (items.length === 0) return null
  return (
    <div className="flex flex-wrap items-center gap-1.5 text-xs">
      <span className="text-muted">{title}</span>
      {items.map((a) => (
        <span
          key={a.attribute_key}
          className="rounded-full border border-border bg-panel-2 px-2 py-0.5"
        >
          {a.name} <span className="tabular-nums text-muted">{formatScore(a.score)}</span>
        </span>
      ))}
    </div>
  )
}

function StatsCard({ onSave }: { onSave: () => void }) {
  const current = useStatsCurrent()
  const snapshots = useSnapshots()
  // undefined = the user has not chosen yet, so the default applies once snapshots load.
  const [choice, setChoice] = useState<number | null | undefined>(undefined)
  const [selected, setSelected] = useState<string | null>(null)
  const today = todayKey()
  const list = snapshots.data
  const compareId = choice !== undefined ? choice : list ? pickDefaultCompare(list, today) : null

  const compared = useSnapshot(compareId)
  const comparedSummary = list?.find((s) => s.id === compareId) ?? null
  const comparedHeader = comparedSummary ? compareTitle(comparedSummary) : null

  const axes = current.data?.axes
  const rows = useMemo(
    () =>
      axes ? mergeRows(axes, compareId !== null ? (compared.data?.values ?? null) : null) : [],
    [axes, compareId, compared.data],
  )

  let body
  if (current.isError) {
    body = <p className="text-sm text-bad">Could not load the stats radar.</p>
  } else if (!current.data) {
    body = <p className="text-sm text-muted">Loading…</p>
  } else if (current.data.axes.length === 0) {
    body = (
      <p className="text-sm text-muted">
        No active attributes. Add at least three in Settings → Stats attributes.
      </p>
    )
  } else {
    const server = current.data
    const ranked =
      server.strengths.length + server.weaknesses.length > 0 ? server : rankFallback(server.axes)
    const showCompared = compareId !== null && comparedSummary !== null
    body = (
      <div className="space-y-3">
        <StatsRadar
          rows={rows}
          comparedLabel={showCompared && compared.data !== undefined ? comparedHeader : null}
        />
        <div className="space-y-1">
          <Chips title="Strengths" keys={ranked.strengths} axes={server.axes} />
          <Chips title="Weakest" keys={ranked.weaknesses} axes={server.axes} />
        </div>
        <StatsTable
          rows={rows}
          comparedHeader={showCompared ? comparedHeader : null}
          comparedLoading={compared.isLoading}
          selectedKey={selected}
          onSelect={(k) => setSelected((cur) => (cur === k ? null : k))}
        />
        <p className="text-xs text-muted">
          <span className="pointer-coarse:hidden">Click</span>
          <span className="hidden pointer-coarse:inline">Tap</span> a row for its history. A no-data
          attribute is shown as “no data”, never 0; on the radar it sits at the centre with a hollow
          dot.
        </p>
        {selected ? <AttributeHistory attributeKey={selected} nowDay={server.day_key} /> : null}
      </div>
    )
  }

  return (
    <Card
      title="Stats"
      action={
        <div className="flex flex-wrap items-center justify-end gap-2 sm:gap-3">
          {list ? (
            <SnapshotCompare snapshots={list} value={compareId} onChange={setChoice} />
          ) : null}
          <Button variant="primary" hotkey="n" onClick={onSave}>
            Save snapshot
          </Button>
        </div>
      }
    >
      {body}
    </Card>
  )
}
