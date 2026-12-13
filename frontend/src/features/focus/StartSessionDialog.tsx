import { useRef, useState, type FormEvent } from 'react'
import {
  Button,
  Card,
  Dialog,
  Field,
  Segmented,
  Select,
  useToast,
  inputClass,
  type SegmentOption,
} from '@/components/ui'
import { useIsPhone } from '@/lib/media'
import { usePrefs } from '@/features/settings'
import { trackByKey, useTracks } from '@/features/tracks'
import { useStartSession } from './api'
import { useFocusHotkey } from './hotkeys'
import { presetLabel } from './timer'
import type { PresetKind, SessionOut, SessionStart } from './types'

const LAST_TRACK_KEY = 'focusos.focus.last_track'

function rememberedTrack(): string | null {
  try {
    return localStorage.getItem(LAST_TRACK_KEY)
  } catch {
    return null
  }
}

function rememberTrack(key: string): void {
  try {
    localStorage.setItem(LAST_TRACK_KEY, key)
  } catch {
    // private mode or storage disabled: the default falls back to the first track
  }
}

/** Values another feature (planner, today) wants pre-filled. Snake_case like the API. */
export interface StartSessionPrefill {
  track_key?: string
  intention?: string
  preset?: PresetKind
  plan_block_id?: number | null
  planned_minutes?: number | null
}

export interface StartSessionDialogProps {
  /** Render as a card on the page (the Focus page's empty state) instead of a modal. */
  inline?: boolean
  /** Modal only: visibility (default true) and the close handler (Esc, backdrop, after start). */
  open?: boolean
  onClose?: () => void
  /** Read when the form mounts; the modal remounts its form on every open. */
  prefill?: StartSessionPrefill
  /** After POST /sessions succeeds, e.g. `navigate('/focus')`. */
  onStarted?: (session: SessionOut) => void
}

/**
 * Track → intention → preset, Enter starts. Under 5 s: the last track is remembered, the
 * preset follows the track's default, the intention field has focus.
 */
export function StartSessionDialog({
  inline = false,
  open = true,
  onClose,
  prefill,
  onStarted,
}: StartSessionDialogProps) {
  if (inline) {
    return (
      <Card title="Start a session">
        <StartSessionForm prefill={prefill} onStarted={onStarted} />
      </Card>
    )
  }
  return (
    <Dialog open={open} onClose={onClose ?? (() => undefined)} title="Start a session">
      <StartSessionForm prefill={prefill} onStarted={onStarted} onClose={onClose} />
    </Dialog>
  )
}

function StartSessionForm({
  prefill,
  onStarted,
  onClose,
}: {
  prefill?: StartSessionPrefill
  onStarted?: (session: SessionOut) => void
  onClose?: () => void
}) {
  const phone = useIsPhone()
  const tracks = useTracks()
  const prefs = usePrefs()
  const start = useStartSession()
  const { toast } = useToast()
  const intentionRef = useRef<HTMLInputElement>(null)
  const [remembered] = useState(rememberedTrack)
  const [trackChoice, setTrackChoice] = useState<string | null>(null)
  const [presetChoice, setPresetChoice] = useState<PresetKind | null>(null)
  const [intention, setIntention] = useState(prefill?.intention ?? '')
  const [error, setError] = useState<string | null>(null)

  const trackList = tracks.data ?? []
  const trackKey =
    [trackChoice, prefill?.track_key, remembered].find(
      (key): key is string => !!key && trackList.some((t) => t.key === key),
    ) ??
    trackList[0]?.key ??
    ''
  const track = trackByKey(trackList, trackKey)
  const presetKind: PresetKind =
    presetChoice ?? prefill?.preset ?? track?.default_preset ?? 'deepwork'
  const presets = prefs.data?.presets
  const presetOptions: SegmentOption<PresetKind>[] = [
    {
      value: 'pomodoro',
      label: presets ? `Pomodoro ${presets.pomodoro.work}/${presets.pomodoro.break}` : 'Pomodoro',
    },
    {
      value: 'deepwork',
      label: presets ? `Deep work ${presets.deepwork.work}/${presets.deepwork.break}` : 'Deep work',
    },
    { value: 'free', label: 'Free run' },
  ]

  const submit = (e?: FormEvent) => {
    e?.preventDefault()
    if (start.isPending) return
    const text = intention.trim()
    if (!trackKey) return setError('Pick a track')
    if (!text) {
      intentionRef.current?.focus()
      return setError('What exactly will you finish?')
    }
    setError(null)
    const body: SessionStart = {
      track_key: trackKey,
      intention: text,
      preset: { kind: presetKind },
      plan_block_id: prefill?.plan_block_id ?? null,
      planned_minutes: prefill?.planned_minutes ?? null,
    }
    start.mutate(body, {
      onSuccess: (session) => {
        rememberTrack(session.track_key)
        toast(
          `Started · ${track?.name ?? session.track_key} · ${presetLabel(session.preset)}`,
          'ok',
        )
        onStarted?.(session)
        onClose?.()
      },
    })
  }

  useFocusHotkey('mod+enter', () => submit(), 'Start session', { whileTyping: true })

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-5">
        <Field label="Track" className="sm:col-span-2">
          <Select
            value={trackKey}
            onChange={(e) => setTrackChoice(e.target.value)}
            options={trackList.map((t) => ({ value: t.key, label: `${t.name} · T${t.tier}` }))}
            placeholder={tracks.isPending ? 'Loading tracks…' : undefined}
            disabled={tracks.isPending}
          />
        </Field>
        <Field label="Intention — what exactly will you finish?" className="sm:col-span-3">
          {/* Raw input: the shared <Input> does not forward a ref, and `s` needs to focus this. */}
          <input
            ref={intentionRef}
            className={inputClass}
            autoFocus={!phone}
            value={intention}
            onChange={(e) => setIntention(e.target.value)}
            placeholder="e.g. 5 Bayes questions from the set, written up"
            maxLength={300}
          />
        </Field>
      </div>
      {phone ? (
        <>
          <div className="grid grid-cols-3 gap-2" role="radiogroup" aria-label="Preset">
            {presetOptions.map((o) => (
              <button
                key={o.value}
                type="button"
                role="radio"
                aria-checked={o.value === presetKind}
                onClick={() => setPresetChoice(o.value)}
                className={`min-h-14 rounded-md border px-1 text-sm leading-tight ${
                  o.value === presetKind
                    ? 'border-accent bg-panel-2 text-fg'
                    : 'border-border text-muted'
                }`}
              >
                {o.label}
              </button>
            ))}
          </div>
          <Button
            type="submit"
            variant="primary"
            className="min-h-16 w-full text-lg"
            disabled={start.isPending || !trackKey}
          >
            Start
          </Button>
        </>
      ) : null}
      {phone ? null : (
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Segmented options={presetOptions} value={presetKind} onChange={setPresetChoice} />
          <Button
            type="submit"
            variant="primary"
            hotkey="enter"
            disabled={start.isPending || !trackKey}
          >
            Start
          </Button>
        </div>
      )}
      {error ? <p className="text-xs text-bad">{error}</p> : null}
    </form>
  )
}
