import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Card } from '@/components/ui'
import { NextActionsCard, usePipelineSummary } from '@/features/applications'
import { PendingProposals } from '@/features/agents'
import { useTodaySummary } from '@/features/focus'
import { HabitChecklist, useHabitsToday } from '@/features/habits'
import { DayPlanCard, NextBlockButton, NowCard, useMvdStatus, usePlan } from '@/features/planner'
import { usePracticeToday } from '@/features/practice'
import { RitualStatus } from '@/features/review'
import { useHealth, usePrefs } from '@/features/settings'
import { NextActionsList, nextActions, useProjects, useTracks } from '@/features/tracks'
import { useIsPhone } from '@/lib/media'
import { formatDayKey, formatMinutes } from '@/lib/time'
import {
  compactLine,
  dueReviewsLine,
  isEveningLocal,
  mvdLine,
  questionsLine,
  sharePct,
  streakSummary,
  tierMinutes,
} from './today'

const DASH = '—'

export function TodayPage() {
  const phone = useIsPhone()
  return phone ? <PhoneToday /> : <FullToday />
}

/**
 * Phone: what's needed in the moment. Now (running session or next block, one tap to start),
 * habits, the day's plan; the desktop overview folds into "More today".
 */
function PhoneToday() {
  const health = useHealth()
  const summary = useTodaySummary()
  const practice = usePracticeToday()
  const habits = useHabitsToday()
  const failed = [health, summary, habits].some((q) => q.isError)
  const line = compactLine({
    focusMinutes: summary.data?.focus_minutes,
    targetMinutes: summary.data?.target_minutes,
    questions: practice.data?.total,
    habitsChecked: habits.data?.checked,
    habitsTotal: habits.data?.total,
  })
  return (
    <div className="space-y-4">
      {failed ? <p className="text-xs text-muted">Can't reach the server</p> : null}
      <header className="space-y-2">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h1 className="text-xl font-semibold">
            {health.data ? formatDayKey(health.data.day_key) : DASH}
          </h1>
          <RitualStatus compact />
        </div>
        {line ? <p className="text-xs text-muted">{line}</p> : null}
      </header>

      <NowCard />

      <Card
        title="Habits"
        action={
          habits.data ? (
            <span className="text-xs text-muted">
              {habits.data.checked}/{habits.data.total}
            </span>
          ) : null
        }
      >
        <HabitChecklist compact />
      </Card>

      <DayPlanCard />

      <details className="rounded-lg border border-border bg-panel px-3">
        <summary className="min-h-11 cursor-pointer text-sm font-medium leading-[2.75rem]">
          More today
        </summary>
        <div className="pb-3">
          <FullToday embedded />
        </div>
      </details>
    </div>
  )
}

/** The full overview (Mac, iPad; on the phone, inside "More today" without its header/plan). */
function FullToday({ embedded = false }: { embedded?: boolean }) {
  const health = useHealth()
  const summary = useTodaySummary()
  const tracks = useTracks()
  const practice = usePracticeToday()
  const mvd = useMvdStatus()
  const habits = useHabitsToday()
  const plan = usePlan()
  const prefs = usePrefs()
  const pipeline = usePipelineSummary()
  const projects = useProjects()

  const failed = [health, summary, tracks, practice, mvd, habits, plan].some((q) => q.isError)

  const s = summary.data
  const focus = s ? s.focus_minutes : null
  const focusPct =
    s && s.target_minutes > 0 ? Math.min(100, (s.focus_minutes / s.target_minutes) * 100) : 0
  const t1 = s && tracks.data ? tierMinutes(s.by_track, tracks.data, 1) : null
  const streaks = habits.data ? streakSummary(habits.data.items) : null
  const mvdInfo = mvd.data ? mvdLine(mvd.data) : null
  const hasPlannedLeft = plan.data ? plan.data.blocks.some((b) => b.status === 'planned') : true
  // Application/project cards render only with content; they share the queries with their cards.
  const hasApplicationActions = pipeline.data
    ? pipeline.data.next_actions.length > 0 || pipeline.data.due_soon.length > 0
    : false
  const hasProjectActions = nextActions(projects.data ?? [], 1).length > 0
  const shutdownTime = prefs.data?.shutdown_time
  const showShutdown =
    plan.data !== undefined &&
    ((shutdownTime !== undefined && isEveningLocal(new Date(), shutdownTime)) ||
      (plan.data !== null && !hasPlannedLeft))

  return (
    <div className="space-y-4">
      {failed && !embedded ? <p className="text-xs text-muted">Can't reach the server</p> : null}

      {embedded ? null : (
        <header className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
          <div>
            <h1 className="text-xl font-semibold">
              {health.data ? formatDayKey(health.data.day_key) : DASH}
            </h1>
            <p className="text-xs text-muted">Day rolls over at 04:00</p>
          </div>
          <RitualStatus compact />
        </header>
      )}

      <div className="grid grid-cols-2 gap-3 text-sm lg:grid-cols-5">
        <Stat
          label="Focus today"
          value={
            s ? `${formatMinutes(s.focus_minutes)} / ${formatMinutes(s.target_minutes)}` : DASH
          }
          sub={s ? `${s.sessions} sessions · ${s.distractions} distractions` : DASH}
          meter={focus === null ? undefined : focusPct}
        />
        <Stat
          label="Tier 1 today"
          valueClass="text-tier1"
          value={t1 === null ? DASH : formatMinutes(t1)}
          sub={s && t1 !== null ? `${sharePct(t1, s.focus_minutes)}% of focus` : DASH}
        />
        <Stat
          label="Questions"
          value={practice.data ? String(practice.data.total) : DASH}
          sub={practice.data ? questionsLine(practice.data.by_kind) : DASH}
          extra={
            mvdInfo ? (
              <div className={`text-xs ${mvdInfo.ok ? 'text-ok' : 'text-warn'}`}>
                {mvdInfo.text}
              </div>
            ) : null
          }
        />
        <Stat
          label="Reviews"
          value={practice.data ? String(practice.data.due_reviews) : DASH}
          sub={practice.data ? dueReviewsLine(practice.data.due_reviews) : DASH}
          extra={
            practice.data && practice.data.due_reviews > 0 ? (
              <Link to="/practice" className="text-xs text-accent hover:underline">
                Review on Practice<span className="pointer-coarse:hidden"> · g q, then r</span>
              </Link>
            ) : null
          }
        />
        <Stat
          label="Streaks"
          value={streaks ? `${streaks.active} / ${streaks.total}` : DASH}
          sub={
            streaks
              ? streaks.longest
                ? `longest ${streaks.longest.streak}${streaks.longest.unit} · ${streaks.longest.name}`
                : 'no active streaks'
              : DASH
          }
          extra={
            streaks?.warning ? (
              <div className="text-xs text-warn">Never miss twice: a habit is at risk</div>
            ) : null
          }
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          {/* Embedded on the phone: Now, habits and the plan are already above. */}
          {embedded ? null : (
            <>
              <NextBlockButton className="w-full" />
              <DayPlanCard />
            </>
          )}
          {hasProjectActions ? (
            <Card title="Projects">
              <NextActionsList />
            </Card>
          ) : null}
        </div>

        <div className="space-y-3">
          {embedded ? null : (
            <Card
              title="Habits"
              action={
                habits.data ? (
                  <span className="text-xs text-muted">
                    {habits.data.checked}/{habits.data.total}
                  </span>
                ) : null
              }
            >
              <HabitChecklist compact />
            </Card>
          )}
          {hasApplicationActions ? (
            <NextActionsCard />
          ) : (
            <p className="px-1 text-xs text-muted">No application next actions</p>
          )}
          <PendingProposals compact limit={3} />
          {showShutdown ? (
            <Card>
              <Link to="/review#shutdown" className="text-sm text-accent hover:underline">
                Evening shutdown →
              </Link>
            </Card>
          ) : null}
        </div>
      </div>
    </div>
  )
}

function Stat({
  label,
  value,
  sub,
  valueClass = '',
  meter,
  extra,
}: {
  label: string
  value: string
  sub?: string
  valueClass?: string
  /** 0–100 */
  meter?: number
  extra?: ReactNode
}) {
  return (
    <div className="rounded-lg border border-border bg-panel px-3 py-2">
      <div className="text-[11px] uppercase tracking-wider text-muted">{label}</div>
      <div className={`text-lg font-semibold ${valueClass}`}>{value}</div>
      {meter !== undefined ? (
        <div className="my-1 h-1 overflow-hidden rounded bg-border">
          <div className="h-full bg-accent" style={{ width: `${meter}%` }} />
        </div>
      ) : null}
      {sub ? <div className="text-xs text-muted">{sub}</div> : null}
      {extra}
    </div>
  )
}
