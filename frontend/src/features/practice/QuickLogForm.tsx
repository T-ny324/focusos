import { useQueryClient } from '@tanstack/react-query'
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
} from 'react'
import {
  Button,
  Field,
  inputClass,
  Kbd,
  MathText,
  Select,
  Textarea,
  useToast,
} from '@/components/ui'
import { isMac, useHotkey } from '@/lib/hotkeys'
import { hasRichMarkup } from '@/lib/richtext'
import { formatClock } from '@/lib/time'
import {
  fetchQuickDefaults,
  practiceKeys,
  useLogQuestion,
  useQuickDefaults,
  useTagSuggestions,
  useUpdateQuestion,
} from './api'
import { KeySegmented } from './KeySegmented'
import {
  DEFAULT_DIFFICULTY,
  DEFAULT_LANGUAGE,
  DIFFICULTIES,
  KIND_LABELS,
  KINDS,
  LANGUAGES,
  OUTCOME_HOTKEYS,
  OUTCOME_LABELS,
  OUTCOMES,
} from './labels'
import { parseMinutes, stopwatchMinutes } from './stats'
import { TagInput } from './TagInput'
import { addTopics, normaliseTopic } from './topics'
import type { QuestionCreate, QuestionKind, QuestionOut, QuestionOutcome } from './types'
import { useStopwatch } from './useStopwatch'

export interface QuickLogFormProps {
  /** Called with the saved question after a successful log (or update in edit mode). */
  onLogged?: (question: QuestionOut) => void
  /** Focus the title field on mount (default true) — that is where typing starts. */
  autoFocus?: boolean
  /** Edit an existing question (PUT, keeps its timestamp) instead of logging a new one. */
  editing?: QuestionOut
}

interface FormState {
  kind: QuestionKind | null
  source: string
  title: string
  topics: string[]
  topicQuery: string
  difficulty: number
  outcome: QuestionOutcome | null
  timeText: string
  language: string
  insight: string
}

function initialState(editing?: QuestionOut): FormState {
  if (!editing) {
    return {
      kind: null,
      source: '',
      title: '',
      topics: [],
      topicQuery: '',
      difficulty: DEFAULT_DIFFICULTY,
      outcome: null,
      timeText: '',
      language: DEFAULT_LANGUAGE,
      insight: '',
    }
  }
  return {
    kind: editing.kind,
    source: editing.source,
    title: editing.title ?? '',
    topics: editing.topics,
    topicQuery: '',
    difficulty: editing.difficulty,
    outcome: editing.outcome,
    timeText: editing.time_minutes === null ? '' : String(editing.time_minutes),
    language: editing.language ?? DEFAULT_LANGUAGE,
    insight: editing.insight ?? '',
  }
}

const KIND_OPTIONS = KINDS.map((k) => ({ value: k, label: KIND_LABELS[k] }))
const DIFFICULTY_OPTIONS = DIFFICULTIES.map((d) => ({ value: String(d), label: String(d) }))
const LANGUAGE_OPTIONS = LANGUAGES.map((l) => ({ value: l, label: l }))
/** Mac keyboards turn alt+letter into a symbol (`ß`), so the form also matches by key code. */
const OUTCOME_BY_CODE: Partial<Record<string, QuestionOutcome>> = {
  KeyS: 'solved',
  KeyF: 'failed',
  KeyH: 'hint',
}

/**
 * The < 20 s question logger. Keyboard-only path: type the title → Enter adds topics →
 * alt+s / alt+f / alt+h sets the outcome from any field → Enter logs. Kind, source and
 * language are pre-filled from GET /quick-defaults and kept between logs.
 */
export function QuickLogForm({ onLogged, autoFocus = true, editing }: QuickLogFormProps) {
  const [form, setForm] = useState<FormState>(() => initialState(editing))
  const [error, setError] = useState<string | null>(null)
  const formRef = useRef<HTMLFormElement>(null)
  const titleRef = useRef<HTMLInputElement>(null)
  const sourceRef = useRef<HTMLInputElement>(null)
  const timeRef = useRef<HTMLInputElement>(null)
  const ids = useId()
  const sourceListId = `${ids}-sources`
  const topicsId = `${ids}-topics`
  const mac = isMac()

  const { toast } = useToast()
  const queryClient = useQueryClient()
  const log = useLogQuestion()
  const update = useUpdateQuestion()
  const stopwatch = useStopwatch()
  const pending = log.isPending || update.isPending

  const patch = useCallback((p: Partial<FormState>) => {
    setForm((f) => ({ ...f, ...p }))
    setError(null)
  }, [])
  const setOutcome = useCallback((outcome: QuestionOutcome) => patch({ outcome }), [patch])

  // --- defaults: kind/source/language pre-fill (applied once per kind) + recent lists ---------
  const defaults = useQuickDefaults(form.kind)
  const recentSources = defaults.data?.recent_sources ?? []
  const recentTopics = defaults.data?.recent_topics ?? []
  const appliedKind = useRef<QuestionKind | null>(editing?.kind ?? null)
  const kind = form.kind
  useEffect(() => {
    if (kind !== null && kind === appliedKind.current) return
    let cancelled = false
    queryClient
      .fetchQuery({
        queryKey: practiceKeys.quickDefaults(kind),
        queryFn: () => fetchQuickDefaults(kind),
        staleTime: 30_000,
      })
      .then((d) => {
        if (cancelled) return
        appliedKind.current = d.kind
        setForm((f) => ({
          ...f,
          kind: d.kind,
          source: d.source ?? f.source,
          language: d.language ?? f.language,
        }))
      })
      .catch(() => undefined) // offline: the form still works, the toast comes from the mutation
    return () => {
      cancelled = true
    }
  }, [kind, queryClient])

  // --- topic autocomplete ----------------------------------------------------------------
  const prefix = normaliseTopic(form.topicQuery)
  const tagQuery = useTagSuggestions(prefix, form.kind)
  const suggestions = prefix ? (tagQuery.data ?? []) : []

  // --- outcome hotkeys: registry (shows in ? overlay) + key-code fallback inside the form ----
  useHotkey(OUTCOME_HOTKEYS.solved, () => setOutcome('solved'), 'Outcome: solved (in log form)', {
    group: 'Practice',
  })
  useHotkey(OUTCOME_HOTKEYS.failed, () => setOutcome('failed'), 'Outcome: failed (in log form)', {
    group: 'Practice',
  })
  useHotkey(OUTCOME_HOTKEYS.hint, () => setOutcome('hint'), 'Outcome: hint (in log form)', {
    group: 'Practice',
  })
  function onFormKeyDown(e: KeyboardEvent<HTMLFormElement>) {
    if (!e.altKey || e.metaKey || e.ctrlKey) return
    const outcome = OUTCOME_BY_CODE[e.code]
    if (!outcome) return
    e.preventDefault()
    e.stopPropagation() // the registry would otherwise handle it again on non-Mac keyboards
    setOutcome(outcome)
  }
  function onInsightKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault()
      formRef.current?.requestSubmit()
    }
  }

  // --- submit ----------------------------------------------------------------------------
  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (pending || form.kind === null) return
    const source = form.source.trim()
    if (!source) {
      setError('Source is required.')
      sourceRef.current?.focus()
      return
    }
    if (form.outcome === null) {
      setError(
        window.matchMedia('(pointer: coarse)').matches
          ? 'Pick an outcome: solved, failed or hint.'
          : `Pick an outcome: ${altLabel('s')} solved · ${altLabel('f')} failed · ${altLabel('h')} hint`,
      )
      return
    }
    const timeText = form.timeText.trim()
    const minutes = parseMinutes(timeText)
    if (timeText && minutes === null) {
      setError('Minutes must be a number (4.5) or mm:ss (3:12).')
      timeRef.current?.focus()
      return
    }

    const body: QuestionCreate = {
      kind: form.kind,
      source,
      title: form.title.trim() || null,
      topics: addTopics(form.topics, form.topicQuery),
      difficulty: form.difficulty,
      outcome: form.outcome,
      time_minutes: minutes,
      language: form.kind === 'leetcode' ? form.language || null : null,
      insight: form.insight.trim() || null,
      url: editing?.url ?? null,
      // logged_at omitted: now on create, unchanged on PUT.
    }
    setError(null)
    if (editing) {
      update.mutate(
        { id: editing.id, body },
        {
          onSuccess: (q) => {
            toast(`Updated · ${q.kind} · ${q.outcome}`, 'ok')
            onLogged?.(q)
          },
        },
      )
      return
    }
    log.mutate(body, {
      onSuccess: (q) => {
        toast(`Logged · ${q.kind} · ${q.outcome}`, 'ok')
        // Keep kind/source/language; clear the per-question fields; restart the clock.
        setForm((f) => ({
          ...f,
          title: '',
          topics: [],
          topicQuery: '',
          outcome: null,
          timeText: '',
          insight: '',
        }))
        stopwatch.restart()
        titleRef.current?.focus()
        onLogged?.(q)
      },
    })
  }

  function altLabel(key: string): string {
    return mac ? `⌥${key}` : `alt+${key}`
  }
  const outcomeOptions = OUTCOMES.map((o) => ({
    value: o,
    label: OUTCOME_LABELS[o],
    hotkey: altLabel(o[0]),
  }))

  const fill = editing ? null : stopwatchMinutes(stopwatch.elapsedSeconds)
  const stopwatchHint: ReactNode = editing ? undefined : (
    <span className="font-mono">
      ⏱ {formatClock(stopwatch.elapsedSeconds)} ·{' '}
      <button
        type="button"
        tabIndex={-1}
        className="underline hover:text-fg"
        onClick={stopwatch.restart}
      >
        reset
      </button>
      {fill !== null ? (
        <>
          {' · '}
          <button
            type="button"
            tabIndex={-1}
            className="underline hover:text-fg"
            title="Copy the stopwatch into the minutes field"
            onClick={() => patch({ timeText: String(fill) })}
          >
            use {fill}
          </button>
        </>
      ) : null}
    </span>
  )

  return (
    <form
      ref={formRef}
      onSubmit={handleSubmit}
      onKeyDown={onFormKeyDown}
      className="space-y-2"
      aria-label={editing ? 'Edit question' : 'Log a question'}
    >
      <div className="flex flex-wrap items-end gap-2">
        <Labelled label="Kind">
          <KeySegmented
            options={KIND_OPTIONS}
            value={form.kind}
            onChange={(k) => patch({ kind: k })}
          />
        </Labelled>
        <Field label="Source" className="w-full sm:w-44">
          <input
            ref={sourceRef}
            list={sourceListId}
            value={form.source}
            onChange={(e) => patch({ source: e.target.value })}
            placeholder="TradingInterview"
            autoComplete="off"
            className={inputClass}
          />
          <datalist id={sourceListId}>
            {recentSources.map((s) => (
              <option key={s} value={s} />
            ))}
          </datalist>
        </Field>
        <Field label="Title" className="w-full flex-1 sm:w-auto sm:min-w-[14rem]">
          <input
            ref={titleRef}
            autoFocus={autoFocus}
            value={form.title}
            onFocus={() => {
              if (!editing) stopwatch.start()
            }}
            onChange={(e) => patch({ title: e.target.value })}
            placeholder="Problem name / number"
            autoComplete="off"
            className={inputClass}
          />
        </Field>
      </div>

      <div>
        <label htmlFor={topicsId} className="mb-1 block text-xs font-medium text-muted">
          Topics{' '}
          <span className="font-normal pointer-coarse:hidden">
            · Enter or comma adds · Tab accepts the first
          </span>
        </label>
        <TagInput
          id={topicsId}
          tags={form.topics}
          onTagsChange={(topics) => patch({ topics })}
          query={form.topicQuery}
          onQueryChange={(topicQuery) => patch({ topicQuery })}
          suggestions={suggestions}
          quickChips={recentTopics}
          placeholder="conditional-prob, dp, two-pointers…"
        />
      </div>

      <div className="flex flex-wrap items-end gap-2">
        <Labelled label="Difficulty">
          <KeySegmented
            options={DIFFICULTY_OPTIONS}
            value={String(form.difficulty)}
            onChange={(d) => patch({ difficulty: Number(d) })}
            digits
          />
        </Labelled>
        <Labelled label="Outcome">
          <KeySegmented options={outcomeOptions} value={form.outcome} onChange={setOutcome} />
        </Labelled>
        <Field label="Minutes" className="w-28" hint={stopwatchHint}>
          <input
            ref={timeRef}
            inputMode="decimal"
            value={form.timeText}
            onChange={(e) => patch({ timeText: e.target.value })}
            placeholder="min"
            autoComplete="off"
            className={`${inputClass} font-mono`}
          />
        </Field>
        {form.kind === 'leetcode' ? (
          <Field label="Language" className="w-28">
            <Select
              options={LANGUAGE_OPTIONS}
              value={form.language}
              onChange={(e) => patch({ language: e.target.value })}
            />
          </Field>
        ) : null}
      </div>

      <Field
        label="Insight"
        hint={
          <>
            Key insight / what I missed · {'$x$'} or {'$$…$$'} renders as maths, {'`code`'} as code
            <span className="pointer-coarse:hidden">
              {' '}
              · <Kbd>mod enter</Kbd> logs from here
            </span>
          </>
        }
      >
        <Textarea
          rows={2}
          value={form.insight}
          onChange={(e) => patch({ insight: e.target.value })}
          onKeyDown={onInsightKeyDown}
          placeholder="Optional"
        />
        {hasRichMarkup(form.insight) ? (
          <MathText
            text={form.insight}
            className="mt-1 rounded-md border border-border bg-panel px-2.5 py-1.5 text-sm text-fg"
          />
        ) : null}
      </Field>

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="primary" hotkey="↵" disabled={pending || form.kind === null}>
          {editing ? 'Save' : 'Log'}
        </Button>
        {error ? (
          <span className="text-xs text-bad">{error}</span>
        ) : (
          <span className="text-xs text-muted pointer-coarse:hidden">
            Enter logs from any field · outcome {altLabel('s')} / {altLabel('f')} / {altLabel('h')}
            {editing ? ' · keeps the original time' : ''}
          </span>
        )}
      </div>
    </form>
  )
}

/** Label for controls that must not sit inside a <label> (clicking it would click a segment). */
function Labelled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="block">
      <span className="mb-1 block text-xs font-medium text-muted">{label}</span>
      {children}
    </div>
  )
}
