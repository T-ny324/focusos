import { useCallback, useEffect, useRef } from 'react'
import { Kbd } from '@/components/ui/Kbd'
import { useHotkey } from '@/lib/hotkeys'
import { useHabitsToday, useToggleCheck } from './api'
import { formatStreak, streakUnit } from './model'
import type { HabitTodayItem } from './types'

const HOTKEY_SLOTS = [1, 2, 3, 4, 5, 6, 7, 8, 9] as const
const DESCRIPTION_MAX = 28

interface Latest {
  items: HabitTodayItem[]
  toggle: (item: HabitTodayItem) => void
}

function shortName(name: string): string {
  return name.length > DESCRIPTION_MAX ? `${name.slice(0, DESCRIPTION_MAX - 1)}…` : name
}

/** One `h <n>` binding. Rendered as a component (not a hook in a loop) so hook order stays static. */
function SlotHotkey({
  n,
  name,
  onFire,
}: {
  n: number
  name: string | undefined
  onFire: (n: number) => void
}) {
  useHotkey(
    `h ${n}`,
    () => onFire(n),
    name === undefined ? `Toggle habit ${n}` : `Toggle ${shortName(name)}`,
    { group: 'Habits', enabled: name !== undefined },
  )
  return null
}

/**
 * Today's check-offs: one row per active habit — checkbox, name, current streak and the
 * never-miss-twice marker. Click or `h 1`…`h 9` toggles (POST/DELETE /habits/{id}/check).
 * `compact` hides descriptions and tightens spacing for the Today page; `large` gives the phone's
 * big thumb-sized toggles; `dayKey` targets another day.
 */
export function HabitChecklist({
  compact = false,
  large = false,
  dayKey,
}: {
  compact?: boolean
  large?: boolean
  dayKey?: string
}) {
  const today = useHabitsToday(dayKey)
  const toggle = useToggleCheck(dayKey)
  const items = today.data?.items ?? []
  const { mutate } = toggle

  // Hotkey handlers register once per slot and read the latest rows through this ref, so a quick
  // double press toggles on then off instead of acting on a stale closure.
  const latest = useRef<Latest>({ items: [], toggle: () => undefined })
  useEffect(() => {
    latest.current = {
      items,
      toggle: (item) => mutate({ id: item.habit.id, checked: !item.checked }),
    }
  })
  const fire = useCallback((n: number) => {
    const item = latest.current.items[n - 1]
    if (item) latest.current.toggle(item)
  }, [])

  if (today.isError) return <p className="text-sm text-bad">Can&apos;t reach the server.</p>
  if (today.isPending) return <p className="text-sm text-muted">…</p>

  return (
    <>
      {HOTKEY_SLOTS.map((n) => (
        <SlotHotkey key={n} n={n} name={items[n - 1]?.habit.name} onFire={fire} />
      ))}
      {items.length === 0 ? (
        <p className="text-sm text-muted">
          No habits yet.
          {compact ? (
            ' Add some on the Habits page.'
          ) : (
            <>
              {' '}
              <span className="pointer-coarse:hidden">Press n to add one.</span>
              <span className="hidden pointer-coarse:inline">Add one below.</span>
            </>
          )}
        </p>
      ) : (
        <ul className={large ? 'space-y-1.5' : compact ? 'space-y-0.5' : 'space-y-1'}>
          {items.map((item, i) => (
            <HabitRow
              key={item.habit.id}
              item={item}
              slot={i < HOTKEY_SLOTS.length ? i + 1 : null}
              compact={compact}
              large={large}
              onToggle={() => latest.current.toggle(item)}
            />
          ))}
        </ul>
      )}
    </>
  )
}

function HabitRow({
  item,
  slot,
  compact,
  large,
  onToggle,
}: {
  item: HabitTodayItem
  slot: number | null
  compact: boolean
  large: boolean
  onToggle: () => void
}) {
  const { habit, checked, streak, missed_yesterday, never_miss_twice_warning } = item
  const description = !compact && habit.description ? habit.description : null
  return (
    <li>
      <button
        type="button"
        role="checkbox"
        aria-checked={checked}
        onClick={onToggle}
        className={
          large
            ? `flex min-h-14 w-full items-center gap-3 rounded-lg border px-3 text-left text-base transition ${
                checked ? 'border-ok/40 bg-ok/10' : 'border-border bg-panel-2/40'
              }`
            : `flex w-full items-center gap-2.5 rounded-md px-1.5 text-left text-sm transition hover:bg-panel-2 pointer-coarse:min-h-11 ${
                compact ? 'py-0.5' : 'py-1'
              }`
        }
      >
        <span
          aria-hidden="true"
          className={`flex shrink-0 items-center justify-center rounded-sm border leading-none ${
            large
              ? 'h-7 w-7 rounded-md text-base'
              : 'h-4 w-4 text-[11px] pointer-coarse:h-6 pointer-coarse:w-6 pointer-coarse:text-sm'
          } ${checked ? 'border-ok bg-ok text-black' : 'border-border bg-panel-2'}`}
        >
          {checked ? '✓' : ''}
        </span>
        <span className="min-w-0 flex-1">
          <span className={`block truncate ${checked ? 'text-muted' : 'text-fg'}`}>
            {habit.name}
          </span>
          {description ? (
            <span className="block truncate text-xs text-muted">{description}</span>
          ) : null}
        </span>
        {never_miss_twice_warning ? (
          <span
            className="shrink-0 rounded-sm border border-warn/50 px-1.5 py-px text-[10px] font-medium uppercase tracking-wider text-warn"
            title="Yesterday was missed. One miss is fine — don't make it two."
          >
            never miss twice
          </span>
        ) : missed_yesterday ? (
          <span className="shrink-0 text-[11px] text-muted" title="Yesterday was unchecked.">
            missed yesterday
          </span>
        ) : null}
        <span
          className="w-7 shrink-0 text-right font-mono text-xs text-muted"
          title={`Current streak: ${formatStreak(streak, streakUnit(habit), 'long')}`}
        >
          {formatStreak(streak, streakUnit(habit))}
        </span>
        {slot !== null ? (
          <span className="shrink-0">
            <Kbd>{`h ${slot}`}</Kbd>
          </span>
        ) : (
          <span className="w-[2.6rem] shrink-0 pointer-coarse:hidden" />
        )}
      </button>
    </li>
  )
}
