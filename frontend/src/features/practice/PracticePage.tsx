import { useState } from 'react'
import { Card, Kbd } from '@/components/ui'
import { useHotkey } from '@/lib/hotkeys'
import { formatDayKey, todayKey } from '@/lib/time'
import { usePracticeToday, useQuestions } from './api'
import { KIND_LABELS, KINDS, TOPIC_WINDOW_WEEKS, TREND_WEEKS } from './labels'
import { QuestionsTable } from './QuestionsTable'
import { QuickLogDialog } from './QuickLogDialog'
import { QuickLogForm } from './QuickLogForm'
import { ReviewDialog } from './ReviewDialog'
import { ReviewQueueCard } from './ReviewQueueCard'
import { TrendChart } from './TrendChart'
import type { QuestionOut } from './types'
import { WeakTopics } from './WeakTopics'

/** Practice log: quick-log form (always open), today's questions, weak topics, weekly trend. */
export function PracticePage() {
  const today = usePracticeToday()
  // The server's day key (04:00 rollover) wins; the local clock is the offline fallback.
  const dayKey = today.data?.day_key ?? todayKey()
  const questions = useQuestions({ start: dayKey, end: dayKey })
  const [editing, setEditing] = useState<QuestionOut | null>(null)
  const [reviewing, setReviewing] = useState(false)
  useHotkey('r', () => setReviewing(true), 'Review due questions', {
    group: 'Practice',
    enabled: !reviewing && editing === null,
  })

  const counts = today.data

  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
        <div>
          <h1 className="text-xl font-semibold">Practice</h1>
          <p className="text-xs text-muted">
            {formatDayKey(dayKey)}
            <span className="pointer-coarse:hidden">
              {' '}
              · <Kbd>q</Kbd> logs from any page
            </span>
          </p>
        </div>
        {counts ? (
          <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
            <Stat label="Today" value={String(counts.total)} />
            {KINDS.map((k) => (
              <Stat key={k} label={KIND_LABELS[k]} value={String(counts.by_kind[k])} />
            ))}
            <Stat label="Solved" value={String(counts.solved)} className="text-ok" />
            <Stat
              label="Failed / hint"
              value={String(counts.failed_or_hint)}
              className="text-bad"
            />
          </div>
        ) : today.isError ? (
          <span className="text-sm text-bad">Can't reach the server.</span>
        ) : null}
      </header>

      <ReviewQueueCard onReview={() => setReviewing(true)} />

      <Card title="Log a question">
        <QuickLogForm />
      </Card>

      <Card title={`Today · ${questions.data?.length ?? 0} logged`}>
        {questions.isError ? (
          <p className="text-sm text-bad">Can't load today's questions.</p>
        ) : (
          <QuestionsTable questions={questions.data ?? []} onEdit={setEditing} />
        )}
      </Card>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Card title={`Weak topics · last ${TOPIC_WINDOW_WEEKS} weeks`}>
          <WeakTopics dayKey={dayKey} />
        </Card>
        <Card title={`Accuracy by week · last ${TREND_WEEKS} weeks`}>
          <TrendChart dayKey={dayKey} />
        </Card>
      </div>

      <ReviewDialog open={reviewing} onClose={() => setReviewing(false)} />
      <QuickLogDialog
        open={editing !== null}
        onClose={() => setEditing(null)}
        editing={editing ?? undefined}
      />
    </div>
  )
}

function Stat({
  label,
  value,
  className = '',
}: {
  label: string
  value: string
  className?: string
}) {
  return (
    <div className="text-right">
      <div className="text-[11px] uppercase tracking-wider text-muted">{label}</div>
      <div className={`font-mono text-base font-semibold ${className}`}>{value}</div>
    </div>
  )
}
