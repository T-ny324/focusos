/**
 * Mirrors backend/modules/sessions/schemas.py field-for-field (snake_case, as the API sends it).
 * Timestamps are ISO-8601 strings in UTC, e.g. "2026-10-26T20:55:34.913255Z".
 */
export type PresetKind = 'pomodoro' | 'deepwork' | 'free'
export type SessionState = 'running' | 'paused' | 'finished'
export type SessionOutcome = 'done' | 'partial' | 'abandoned'

/** As returned: timed presets carry both minute counts, a free run carries null. */
export interface TimerPreset {
  kind: PresetKind
  work_minutes: number | null
  break_minutes: number | null
}

/** Request form of TimerPreset: omitted minutes are filled from prefs `presets` for timed kinds. */
export interface TimerPresetInput {
  kind?: PresetKind
  work_minutes?: number | null
  break_minutes?: number | null
}

export interface SessionStart {
  track_key: string
  /** "What exactly will I finish?" (1–300 chars). */
  intention: string
  preset?: TimerPresetInput
  plan_block_id?: number | null
  /** Defaults to the resolved work minutes (null for a free run). */
  planned_minutes?: number | null
}

export interface SessionUpdate {
  intention?: string | null
  /** `null` clears the notes. */
  notes?: string | null
}

export interface SessionFinish {
  focus_rating: number
  outcome: SessionOutcome
  interruptions?: number
  notes?: string | null
  /** Defaults to now on the server. */
  ended_at?: string | null
}

export interface DistractionCreate {
  note: string
}

export interface DistractionOut {
  id: number
  session_id: number
  at: string
  note: string
}

export interface SessionOut {
  id: number
  track_key: string
  intention: string
  preset: TimerPreset
  plan_block_id: number | null
  day_key: string
  state: SessionState
  started_at: string
  ended_at: string | null
  paused_at: string | null
  paused_seconds: number
  planned_minutes: number | null
  actual_minutes: number | null
  interruptions: number
  focus_rating: number | null
  outcome: SessionOutcome | null
  notes: string | null
  distractions: DistractionOut[]
}

export interface TrackMinutes {
  track_key: string
  minutes: number
  sessions: number
}

/** Finished sessions of the day; `current_session_id` is the open session whatever day it started. */
export interface TodaySummary {
  day_key: string
  focus_minutes: number
  sessions: number
  by_track: TrackMinutes[]
  distractions: number
  avg_focus_rating: number | null
  current_session_id: number | null
  /** Prefs `daily_focus_target_minutes` (300 if unset). */
  target_minutes: number
}

export interface HourDowCell {
  dow: number
  hour: number
  minutes: number
  sessions: number
  avg_rating: number | null
}

export interface SessionRange {
  start: string
  end: string
}
